"""What to eat next, from the dishes in the catalogue that the user's food rules allow."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from app.coach.factsheet import guide_items, load_items
from app.domain.day_goals import saturated_fat_g
from app.domain.food_groups import countable_sugars
from app.domain.food_rules import OK, check_all
from app.domain.next_meal import Dish, DishFood, Need, meal_kcal, suggest
from app.domain.values import Nutrient, Range
from app.services import food_info, food_rules
from app.services.day_picture import picture, targets_or_none
from app.services.logging import meal, meal_item

_USED = (
    Nutrient.ENERGY_KCAL, Nutrient.PROTEIN, Nutrient.FIBRE, Nutrient.SALT, Nutrient.SUGARS,
    Nutrient.SATURATED_FAT,
)
_RECENT_DAYS = 2
_ITEMS_SQL = sa.text(
    """
    SELECT t.id, t.name, t.name_en, i.id AS item_id, i.product_id, i.grams, nv.nutrient, nv.lower, nv.upper
    FROM meal_template t
    JOIN meal_template_item i ON i.template_id = t.id
    LEFT JOIN LATERAL (
        SELECT s.active_revision_id AS rev FROM product_state s
        WHERE s.product_id = i.product_id AND s.status = 'active' AND (s.release_id IS NULL
              OR s.release_id = (SELECT release_id FROM active_release WHERE singleton))
        ORDER BY s.release_id NULLS FIRST LIMIT 1
    ) live ON true
    LEFT JOIN nutrient_value nv ON nv.revision_id = live.rev AND nv.known
         AND nv.nutrient = ANY(:nutrients)
    WHERE t.chain IS NULL AND t.moment IS NOT DISTINCT FROM :moment
    ORDER BY t.id, i.position
    """
)


def dishes(conn: Connection, meal_type: str) -> tuple[list[Dish], int]:
    """The dishes for this meal that pass the user's rules, and how many the rules left out."""
    rules, _ = food_rules.load(conn)
    moment = meal_type if meal_type in ("breakfast", "snack") else None
    names: dict[int, str] = {}
    foods: dict[int, dict[int, tuple[int, Decimal]]] = defaultdict(dict)  # item: product, grams
    values: dict[int, dict[Nutrient, Range]] = defaultdict(dict)
    for r in conn.execute(_ITEMS_SQL, {"moment": moment, "nutrients": [n.value for n in _USED]}):
        names[r.id] = r.name_en or r.name
        foods[r.id][r.item_id] = (r.product_id, r.grams)
        if r.nutrient:
            values[r.product_id][Nutrient(r.nutrient)] = Range(r.lower, r.upper)
    infos = food_info.load(conn, {p for items in foods.values() for p, _ in items.values()})

    out, left_out = [], 0
    for template_id, by_item in foods.items():
        items = list(by_item.values())
        verdict = check_all([infos[p].food for p, _ in items], rules)
        if verdict.status != OK:
            left_out += 1
            continue
        parts = []
        for p, g in items:
            nutrients: dict[Nutrient, Range | None] = {}
            for n in _USED:
                per_100 = values[p].get(n)
                part = None if per_100 is None else per_100.scale(g / 100, g / 100)
                if part is not None and n is Nutrient.SUGARS:
                    part = countable_sugars(part, Range.point(g), infos[p].milk_sugar)
                nutrients[n] = part
            parts.append(DishFood(infos[p].name, infos[p].group, g, nutrients))
        totals = {
            n: None if any(x.nutrients[n] is None for x in parts)
            else sum((x.nutrients[n] for x in parts), Range.point(Decimal(0)))
            for n in _USED
        }
        out.append(Dish(template_id, names[template_id], tuple(parts), totals,
                        tuple(verdict.notes)))
    return out, left_out


def _need(
    conn: Connection, day: date, meal_type: str, items: list[dict[str, Any]],
    targets: dict[str, Any] | None,
) -> Need:
    eaten: dict[Nutrient, Decimal] = defaultdict(Decimal)
    for it in items:
        if it["day"] == day:
            for n in _USED:
                value = it["nutrients"].get(n)
                if value is not None and value.known and value.range is not None:
                    eaten[n] += value.range.lower
    target = Decimal(targets["kcal"]) if targets and targets["kcal"] else None
    recent = conn.execute(
        sa.select(meal_item.c.dish).join(meal, meal.c.id == meal_item.c.meal_id).where(
            meal.c.day.between(day - timedelta(days=_RECENT_DAYS), day),
            meal_item.c.dish.is_not(None),
        ).distinct()
    ).scalars()
    done = frozenset(conn.execute(
        sa.select(meal.c.meal_type).where(
            meal.c.day == day,
            meal.c.skipped | sa.exists().where(meal_item.c.meal_id == meal.c.id),
        )
    ).scalars())
    return Need(
        day=day,
        kcal=meal_kcal(target, eaten[Nutrient.ENERGY_KCAL], meal_type, done) if target else None,
        fat_limit=saturated_fat_g(target) if target else None,
        protein_left=(
            Decimal(targets["protein_g"]) - eaten[Nutrient.PROTEIN]
            if targets and targets["protein_g"] else None
        ),
        eaten=eaten,
        week=guide_items(items),
        recent=frozenset(recent),
    )


def suggestions(conn: Connection, day: date, meal_type: str) -> dict[str, Any]:
    options, left_out = dishes(conn, meal_type)
    items = load_items(conn, [day - timedelta(days=day.weekday()), day])
    targets = targets_or_none(conn, day)
    need = _need(conn, day, meal_type, items, targets)
    today = [i for i in items if i["day"] == day]
    return {
        "meal_kcal": None if need.kcal is None else need.kcal.quantize(Decimal(1)),
        "left_out": left_out,
        "suggestions": [
            {
                "template_id": s.dish.id, "name": s.dish.name, "scale": s.scale,
                "kcal": s.kcal.quantize(Decimal(1)),
                "reasons": list(s.reasons), "cautions": list(s.cautions),
                "notes": list(s.dish.notes),
                # The day as it would be with this dish added.
                **picture(today, targets, s.dish.foods, s.scale),
            }
            for s in suggest(options, need)
        ],
    }
