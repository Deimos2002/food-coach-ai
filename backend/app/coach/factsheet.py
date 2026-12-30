"""Weekly fact sheet (weekly-coach spec §2.6): the one anonymous document the coach may see.

It joins the week's logged items (their frozen ``meal_item.nutrients`` snapshots), day
statuses, daily targets, guideline cards and the live catalogue, and runs the pure domain
rules over them: ``evaluate_week`` for facts, ``top_contributors`` for who drove a fact and
``find_swaps`` for catalogue variants. No identity goes in: the only names are food and
product names. Decimals are carried as strings, unknown values are listed, never zeroed.

``item_refs`` on each contributor link the Week screen's numbers back to their items, and
``product_id`` on each swap links it to the catalogue; both are excluded from the hash and
stripped by ``llm_view``.
"""

from __future__ import annotations

import copy
import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from app.db.tables import product
from app.domain.contributors import ItemContribution, top_contributors
from app.domain.day_state import DayItem
from app.domain.day_status import DayStatus
from app.domain.food_groups import FoodGroup, countable_sugars
from app.domain.food_guide import GuideItem, GuideLine, days_brought, evaluate_guide
from app.domain.item_calc import ItemNutrient
from app.domain.plate import short_name
from app.domain.swaps import SwapCandidate
from app.domain.values import Nutrient, Qualifier, Range
from app.domain.week_rules import (
    Card,
    RuleFact,
    WeekDay,
    evaluate_week,
    iso_week_days,
    week_coverage,
)
from app.services import food_info
from app.services import weights as weights_svc
from app.services.logging import (
    COOKING_ADDITION_NUTRIENTS,
    day_table,
    dec,
    meal,
    meal_item,
    nutrients_from_json,
)
from app.services.profile import ProfileError, get_targets, profile_table
from app.services.swaps import SwapFinder

SCHEMA_VERSION = 1
# Facts that call for contributors; swaps only where less of N is the direction of travel.
_CONTRIBUTOR_CLAIMS = frozenset({"exceeds", "above", "below"})
_SWAP_CLAIMS = frozenset({"exceeds", "above"})
_UNKNOWN = ItemNutrient(False, None, Qualifier.NONE)
_TENTH = Decimal("0.1")

# (product id, nutrient) -> the product as listed and what could replace it.
Swaps = Callable[[int, Nutrient], tuple[SwapCandidate | None, list[SwapCandidate]]]


def load_items(conn: Connection, days: list[date]) -> list[dict[str, Any]]:
    rows = conn.execute(
        sa.select(
            meal.c.day,
            meal_item.c.meal_id,
            meal_item.c.id,
            meal_item.c.resolved_product_id,
            meal_item.c.nutrients,
            meal_item.c.qty_lower,
            meal_item.c.qty_upper,
            meal_item.c.unit,
            product.c.name,
            product.c.kind,
            product.c.owner,
            product.c.includes_cooking_additions,
            product.c.density_g_per_ml,
        )
        .join(meal, meal.c.id == meal_item.c.meal_id)
        .join(product, product.c.id == meal_item.c.resolved_product_id)
        .where(meal.c.day.between(days[0], days[-1]))
        .order_by(meal.c.day, meal_item.c.meal_id, meal_item.c.id)
    ).mappings().all()
    infos = food_info.load(conn, [r["resolved_product_id"] for r in rows])
    out = []
    for r in rows:
        info = infos[r["resolved_product_id"]]
        amount = Range(r["qty_lower"], r["qty_upper"])
        nutrients = nutrients_from_json(r["nutrients"])
        sugars = nutrients.get(Nutrient.SUGARS)
        if sugars is not None and sugars.known and sugars.range is not None:
            # The French limit does not count milk sugars (docs/design/france-first.md).
            nutrients = {**nutrients, Nutrient.SUGARS: replace(
                sugars, range=countable_sugars(sugars.range, amount, info.milk_sugar)
            )}
        # A.3, as in the day view: an undeclared user dish is unresolved for salt and fat.
        undeclared = (
            r["kind"] == "dish" and r["owner"] == "user"
            and r["includes_cooking_additions"] != "yes"
        )
        out.append({
            "day": r["day"],
            "meal_id": r["meal_id"],
            "item_id": r["id"],
            "product_id": r["resolved_product_id"],
            "name": r["name"],
            "nutrients": nutrients,
            "amount": amount,
            "unit": r["unit"],
            "density": r["density_g_per_ml"],
            "group": info.group,
            "unresolved_for": COOKING_ADDITION_NUTRIENTS if undeclared else frozenset(),
        })
    return out


def _target(conn: Connection, day: date) -> tuple[int | None, int | None]:
    try:
        t = get_targets(conn, day)
    except ProfileError:
        return None, None
    return t["kcal"], t["protein_g"]


def _cards(conn: Connection) -> list[Card]:
    rows = conn.execute(
        sa.text("SELECT id, threshold, verified_by_user_at FROM guideline_card ORDER BY id")
    ).mappings()
    return [Card(r["id"], r["threshold"], r["verified_by_user_at"] is not None) for r in rows]


def current_goal(conn: Connection, day: date) -> dict[str, str] | None:
    """The user's goal. None without a profile, and when no calorie target can be given for it:
    the coach then has no goal to work towards."""
    try:
        if get_targets(conn, day)["withheld"]:
            return None
    except ProfileError:
        pass
    row = conn.execute(
        sa.select(profile_table.c.goal, profile_table.c.pace_pct_per_week)
    ).first()
    if row is None:
        return None
    return {"type": row.goal, "pace_pct_per_week": dec(row.pace_pct_per_week)}


def _trend(conn: Connection, days: list[date]) -> dict[str, str] | None:
    points = [p for p in weights_svc.trend(conn) if days[0] <= p.day <= days[-1]]
    if not points:
        return None
    return {
        "kg_start": dec(points[0].trend.quantize(_TENTH)),
        "kg_end": dec(points[-1].trend.quantize(_TENTH)),
    }


def _share(d: Decimal) -> str:
    return format(d.quantize(Decimal("0.01")), "f")


def _nutrient_unit(nutrient: Nutrient) -> str:
    return "kcal" if nutrient is Nutrient.ENERGY_KCAL else "g"


def _fact_json(
    fact: RuleFact,
    items: list[dict[str, Any]],
    counters: dict[str, int],
    swaps: Swaps,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": fact.id,
        "rule": fact.rule,
        "claim": fact.claim,
        "values": dict(fact.values),
        "days": [d.isoformat() for d in fact.days],
        "card_id": fact.card_id,
        "message": fact.message,
        "contributors": [],
        "unknown_for": [],
        "additions_undeclared": [],
        "swaps": [],
    }
    if fact.claim not in _CONTRIBUTOR_CLAIMS or not fact.days:
        return out
    on_days = [it for it in items if it["day"] in set(fact.days)]
    contributions = []
    undeclared_ids: set[int] = set()
    for it in on_days:
        value = it["nutrients"].get(fact.nutrient, _UNKNOWN)
        if fact.nutrient in it["unresolved_for"] and value.known and value.range is not None:
            # A.3, as in the day view: a dish with undeclared cooking additions keeps its
            # recorded lower bound but is open-ended, so its upper bound (and therefore the
            # fact's total upper bound) is unknown. It is listed under
            # ``additions_undeclared`` (the day view's name for it), not ``unknown_for``,
            # which holds values that are entirely unknown.
            value = ItemNutrient(True, Range(value.range.lower, None), value.qualifier)
            undeclared_ids.add(it["product_id"])
        contributions.append(ItemContribution(it["product_id"], it["name"], value))
    top, unknown_for = top_contributors(contributions)
    out["unknown_for"] = sorted(set(unknown_for))
    out["additions_undeclared"] = sorted(
        {it["name"] for it in on_days if it["product_id"] in undeclared_ids}
    )
    for c in top:
        counters["C"] += 1
        cid = f"C{counters['C']}"
        out["contributors"].append({
            "id": cid,
            "name": c.name,
            # Shares keep their two places ("0.38"), as quantized by top_contributors.
            "share": [_share(c.share[0]), None if c.share[1] is None else _share(c.share[1])],
            # Its recorded amount over the fact's days, so a swap's weekly saving can be
            # computed in code (coach_stats) instead of by the model.
            "recorded": [dec(c.lower), dec(c.upper)],
            "additions_undeclared": c.product_id in undeclared_ids,
            "item_refs": [
                {"day": it["day"].isoformat(), "meal_id": it["meal_id"], "item_id": it["item_id"]}
                for it in on_days
                if it["product_id"] == c.product_id
            ],
        })
        if fact.claim not in _SWAP_CLAIMS:
            continue
        target, found = swaps(c.product_id, fact.nutrient)
        for s in found:
            counters["S"] += 1
            out["swaps"].append({
                "id": f"S{counters['S']}",
                "for": cid,
                "name": s.name,
                # For the Week screen; stripped by llm_view (the LLM only needs S#).
                "product_id": s.product_id,
                "at_store": s.at_store,
                "values": {
                    "from_lower": dec(target.value.range.lower),
                    "to_upper": dec(s.value.range.upper),
                    "unit": f"{_nutrient_unit(fact.nutrient)}/100{s.basis_unit.value}",
                    # Both values are the live catalogue revision's per-100 values, not
                    # the logged snapshot (user overrides are not applied).
                    "basis": "catalogue_per_100",
                },
            })
    return out


# Keys the LLM never sees and the hash ignores: item links, swap product ids, the usual store.
_PRIVATE_KEYS = frozenset({"item_refs", "product_id", "at_store"})


def _strip_refs(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _strip_refs(v) for k, v in obj.items() if k not in _PRIVATE_KEYS}
    if isinstance(obj, list):
        return [_strip_refs(v) for v in obj]
    return obj


def sheet_hash(sheet: Mapping[str, Any]) -> str:
    """SHA-256 of the canonical sorted JSON, without ``hash``, ``item_refs`` and swap
    ``product_id``."""
    body = _strip_refs({k: v for k, v in sheet.items() if k != "hash"})
    text = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def assemble_sheet(
    *, week: str, coverage: Any, days_included: list[str], days_missing: list[str],
    facts: list[dict[str, Any]], goal: dict[str, str] | None, trend: dict[str, str] | None,
) -> dict[str, Any]:
    """The sheet's top level, with its hash. Pure: shared by ``build_fact_sheet``, the eval
    fixture generator and the fixture key-set test."""
    sheet: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "week": week,
        "coverage": coverage,
        "days_included": days_included,
        "days_missing": days_missing,
        "facts": facts,
        "goal": goal,
        "trend": trend,
    }
    sheet["hash"] = sheet_hash(sheet)
    return sheet


def build_fact_sheet(
    conn: Connection, iso_week: str, finder: SwapFinder | None = None
) -> dict[str, Any]:
    """The week's fact sheet. Raises ValueError for a malformed or impossible ISO week.
    Pass a ``finder`` to read which swaps still need their ingredients checked.

    Call it inside ``snapshot_connection`` so every read sees one snapshot.
    """
    days = iso_week_days(iso_week)
    statuses = {
        r.day: DayStatus(r.status)
        for r in conn.execute(
            sa.select(day_table.c.day, day_table.c.status).where(
                day_table.c.day.between(days[0], days[-1])
            )
        )
    }
    items = load_items(conn, days)
    week_days: list[WeekDay] = []
    for d in days:
        status = statuses.get(d, DayStatus.NOT_LOGGED)
        kcal, protein = _target(conn, d)
        week_days.append(WeekDay(
            day=d,
            status=status,
            items=tuple(
                DayItem(it["name"], it["nutrients"], it["unresolved_for"])
                for it in items if it["day"] == d
            ),
            target_kcal=kcal,
            target_protein_g=protein,
        ))
    logged = [w for w in week_days if w.status is not DayStatus.NOT_LOGGED]
    facts = evaluate_week(iso_week, logged, _cards(conn))
    counters = {"C": 0, "S": 0}
    finder = finder or SwapFinder(conn)
    return assemble_sheet(
        week=iso_week,
        coverage=week_coverage(iso_week, week_days),
        days_included=[w.day.isoformat() for w in logged],
        days_missing=[w.day.isoformat() for w in week_days if w not in logged],
        facts=[_fact_json(f, items, counters, finder) for f in facts],
        goal=current_goal(conn, days[-1]),
        trend=_trend(conn, days),
    )


def build_guide(conn: Connection, iso_week: str) -> list[dict[str, Any]]:
    """The week against the French food guide, for the Week screen. Decimals as strings."""
    days = iso_week_days(iso_week)
    items = guide_items(load_items(conn, days))
    brought = days_brought(items, days)
    return [
        {
            **guide_json(x),
            "days": [
                {
                    "day": m.day.isoformat(), "amount": dec(m.amount.quantize(Decimal(1))),
                    "foods": list(dict.fromkeys(short_name(f) for f in m.foods)),
                }
                for m in brought[x.key]
            ],
        }
        for x in evaluate_guide(items, complete_set(conn, days[0], days[-1]))
    ]


def _guide_item(i: Mapping[str, Any]) -> GuideItem:
    amount, approx = i["amount"], False
    if i["group"] in (FoodGroup.JUICE, FoodGroup.SUGARY_DRINK) and i["unit"] == "g":
        if density := i.get("density"):
            amount = amount.scale(1 / density, 1 / density)
        else:
            approx = True
    return GuideItem(i["day"], i["meal_id"], i["name"], i["group"], amount, approx)


def guide_items(items: list[dict[str, Any]]) -> list[GuideItem]:
    return [_guide_item(i) for i in items]


def guide_json(x: GuideLine) -> dict[str, Any]:
    return {
        "key": x.key, "kind": x.kind, "unit": x.unit, "target": dec(x.target),
        "lower": dec(x.lower.quantize(Decimal(1))),
        "upper": None if x.upper is None else dec(x.upper.quantize(Decimal(1))),
        "status": x.status, "foods": list(x.foods), "days_over": x.days_over, "approx": x.approx,
    }


def complete_set(conn: Connection, first: date, last: date) -> set[date]:
    return set(conn.execute(
        sa.select(day_table.c.day).where(
            day_table.c.day.between(first, last),
            day_table.c.status == DayStatus.COMPLETE.value,
        )
    ).scalars())


def complete_days(conn: Connection, iso_week: str) -> int:
    days = iso_week_days(iso_week)
    return len(complete_set(conn, days[0], days[-1]))


def llm_view(sheet: Mapping[str, Any]) -> dict[str, Any]:
    """What the LLM may see: the sheet without ``item_refs`` and swap ``product_id``.
    Does not mutate ``sheet``."""
    return _strip_refs(copy.deepcopy(dict(sheet)))
