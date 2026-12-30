"""What a food is, beyond its nutrients: its group, category, stores, ingredients, labels.

Filled by the importers and by Open Food Facts lookups (table ``product_info``). A product
without a row is still classified, by its name. Table definitions mirror migration
``0009_france_first``.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Connection

from app.domain.food_groups import FoodGroup, classify_packaged, is_light_drink, milk_sugar
from app.domain.food_rules import Food
from app.domain.plate import family
from app.domain.values import Nutrient, Range

metadata = sa.MetaData()
product_info = sa.Table(
    "product_info",
    metadata,
    sa.Column("product_id", sa.Integer, primary_key=True),
    sa.Column("food_group", sa.Text),
    sa.Column("category", sa.Text),
    sa.Column("stores", sa.Text),
    sa.Column("milk_sugar_lower", sa.Numeric(asdecimal=True)),
    sa.Column("milk_sugar_upper", sa.Numeric(asdecimal=True)),
    sa.Column("ingredients", sa.Text),
    sa.Column("allergens", ARRAY(sa.Text)),
    sa.Column("traces", ARRAY(sa.Text)),
    sa.Column("labels", ARRAY(sa.Text)),
    sa.Column("checked_at", sa.DateTime(timezone=True)),
)


@dataclass(frozen=True)
class FoodInfo:
    product_id: int
    name: str
    group: FoodGroup | None
    milk_sugar: Range
    food: Food
    category: str | None
    stores: str | None
    checked: bool


def save(conn: Connection, rows: Sequence[Mapping[str, Any]]) -> None:
    """Upsert rows that all have the same keys; columns not given keep their value."""
    if not rows:
        return
    statement = pg_insert(product_info)
    keys = [k for k in rows[0] if k != "product_id"]
    statement = statement.on_conflict_do_update(
        index_elements=["product_id"], set_={k: statement.excluded[k] for k in keys}
    )
    conn.execute(statement, [dict(r) for r in rows])


def _tags(value: Any) -> list[str] | None:
    return [str(t) for t in value] if isinstance(value, list) else None


def _decimal(raw: Any) -> Decimal | None:
    try:
        value = Decimal(str(raw))
    except (ArithmeticError, ValueError):
        return None
    return value if value.is_finite() else None


def details(product_id: int, record: Mapping[str, Any]) -> dict[str, Any]:
    """What one full Open Food Facts record says a product is made of."""
    ingredients = record.get("ingredients_text_fr") or record.get("ingredients_text") or None
    allergens, traces = _tags(record.get("allergens_tags")), _tags(record.get("traces_tags"))
    return {
        "product_id": product_id,
        "ingredients": ingredients,
        # An empty list only means "none" when the ingredients were entered.
        "allergens": allergens if allergens or ingredients else None,
        "traces": traces if traces or ingredients else None,
        "labels": _tags(record.get("labels_tags")),
        "checked_at": datetime.now(UTC),
    }


def from_off(product_id: int, record: Mapping[str, Any]) -> dict[str, Any]:
    """The whole ``product_info`` row for one full Open Food Facts record."""
    category = record.get("main_category_en") or next(
        iter(reversed(record.get("categories_tags") or [])), None
    )
    name = record.get("product_name_fr") or record.get("product_name") or ""
    group = classify_packaged(
        category, name, _decimal((record.get("nutriments") or {}).get("sugars_100g")),
        record.get("pnns_groups_2"),
    )
    return {
        **details(product_id, record),
        "food_group": group.value if group else None,
        "category": category,
        "stores": record.get("stores") or None,
    }


_SQL = sa.text(
    """
    SELECT p.id, p.name, p.name_en, p.brand, p.barcode, p.kind, p.owner,
           i.product_id IS NOT NULL AS has_info, i.food_group, i.category, i.stores,
           i.milk_sugar_lower, i.milk_sugar_upper, i.ingredients, i.allergens, i.traces,
           i.labels, i.checked_at, s.lower AS sugars, a.lower AS alcohol
    FROM product p
    LEFT JOIN product_info i ON i.product_id = p.id
    LEFT JOIN LATERAL (
        SELECT ps.active_revision_id AS rev FROM product_state ps
        WHERE ps.product_id = p.id AND (ps.release_id IS NULL OR ps.release_id =
              (SELECT release_id FROM active_release WHERE singleton))
        ORDER BY ps.release_id NULLS FIRST LIMIT 1
    ) live ON true
    LEFT JOIN nutrient_value s ON s.revision_id = live.rev AND s.nutrient = :sugars AND s.known
    LEFT JOIN nutrient_value a ON a.revision_id = live.rev AND a.nutrient = :alcohol AND a.known
    WHERE p.id = ANY(:ids)
    """
)


def _tagset(value: list[str] | None) -> frozenset[str] | None:
    return None if value is None else frozenset(value)


def load(conn: Connection, product_ids: Iterable[int]) -> dict[int, FoodInfo]:
    ids = sorted(set(product_ids))
    if not ids:
        return {}
    out: dict[int, FoodInfo] = {}
    rows = conn.execute(
        _SQL, {"ids": ids, "sugars": Nutrient.SUGARS.value, "alcohol": Nutrient.ALCOHOL.value}
    ).mappings()
    for r in rows:
        if r["has_info"]:
            group = FoodGroup(r["food_group"]) if r["food_group"] else None
        elif r["kind"] == "dish":
            group = None  # a dish typed by hand: its content is not known
        else:
            group = classify_packaged(None, r["name"], r["sugars"])
        if group is FoodGroup.DRINK and is_light_drink(f"{r['name']} {r['name_en'] or ''}"):
            group = FoodGroup.SUGARY_DRINK
        measured = r["milk_sugar_lower"] is not None
        out[r["id"]] = FoodInfo(
            product_id=r["id"],
            name=r["name"],
            group=group,
            milk_sugar=(
                Range(r["milk_sugar_lower"], r["milk_sugar_upper"]) if measured
                else milk_sugar(group, r["name"])
            ),
            food=Food(
                name=" / ".join(dict.fromkeys(n for n in (r["name"], r["name_en"]) if n)),
                group=group,
                # Only the French food table's plain foods are known by their name alone.
                packaged=bool(r["barcode"] or r["brand"] or r["owner"] == "user"),
                ingredients=r["ingredients"],
                allergens=_tagset(r["allergens"]),
                traces=_tagset(r["traces"]),
                labels=_tagset(r["labels"]),
                alcohol=r["alcohol"],
            ),
            category=r["category"],
            stores=r["stores"],
            checked=r["checked_at"] is not None,
        )
    return out


def mark(conn: Connection, foods: Iterable[dict[str, Any]]) -> None:
    """Adds to each food its kind, which gives it the colour and drawing it has on the plate."""
    foods = list(foods)
    infos = load(conn, [f["product_id"] for f in foods])
    for f in foods:
        f["group"] = infos[f["product_id"]].group
        f["family"] = family(f["group"])
