"""The day as the screens draw it: the plate, the goals, and both with an idea added.

Everything is computed here so that the browser only draws (docs/design/plate-look.md).
"""

from __future__ import annotations

from collections.abc import Container, Mapping, Sequence
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import uuid4

from sqlalchemy.engine import Connection, Engine

from app.coach.factsheet import load_items
from app.domain.day_goals import evaluate_day
from app.domain.day_state import DayItem
from app.domain.food_groups import FoodGroup
from app.domain.item_calc import ItemNutrient
from app.domain.next_meal import DishFood
from app.domain.plate import Plate, PlateFood, family, plate
from app.domain.targets import FOR_ADULTS
from app.domain.values import Qualifier, Range
from app.services.logging import AddItemIn, add_item, create_meal, dec, get_day
from app.services.privacy import require_generation
from app.services.profile import ProfileError, for_minor, get_targets

_NONE = Range.point(Decimal(0))


def targets_or_none(conn: Connection, day: date) -> dict[str, Any] | None:
    try:
        return get_targets(conn, day)
    except ProfileError:
        if for_minor(conn, day):  # no weigh-in yet, but the age is known
            return {"kcal": None, "protein_g": None, "withheld": FOR_ADULTS}
        return None


def adult_references(targets: Mapping[str, Any] | None) -> bool:
    return targets is None or targets["withheld"] != FOR_ADULTS


def _fruit_veg(foods: Sequence[PlateFood]) -> Range:
    """Grams of fruit and vegetables; the upper end adds the foods that may hold some."""
    known = sum((f.grams for f in foods if f.group is FoodGroup.FRUIT_VEG), _NONE)
    maybe = sum((f.grams for f in foods if f.group in (None, FoodGroup.DISH)), _NONE)
    return Range(known.lower, (known + maybe).upper)


def plate_json(drawn: Plate) -> dict[str, Any]:
    return {
        "fill": dec(drawn.fill.quantize(Decimal("0.001"))),
        "slices": [
            {
                "name": s.name, "family": s.family, "group": s.group,
                "lower": dec(s.grams.lower.quantize(Decimal(1))),
                "upper": None if s.grams.upper is None
                else dec(s.grams.upper.quantize(Decimal(1))),
                "share": dec(s.share.quantize(Decimal("0.0001"))),
                "foods": s.foods, "fresh": s.fresh,
            }
            for s in drawn.slices
        ],
    }


def picture(
    items: Sequence[Mapping[str, Any]], targets: Mapping[str, Any] | None,
    idea: Sequence[DishFood] = (), scale: Decimal = Decimal(1), fresh: Container[int] = (),
) -> dict[str, Any]:
    """``items``: one day from ``load_items``. ``idea``: the foods of a dish being tried.
    ``fresh``: the items that are being tried."""
    foods = [
        PlateFood(i["name"], i["group"], i["amount"], i["unit"], i["item_id"] in fresh)
        for i in items
    ]
    eaten = [DayItem(i["name"], i["nutrients"], i["unresolved_for"]) for i in items]
    for f in idea:
        foods.append(PlateFood(f.name, f.group, Range.point(f.grams * scale), fresh=True))
        eaten.append(DayItem(f.name, {
            n: ItemNutrient(r is not None, None if r is None else r.scale(scale, scale),
                            Qualifier.NONE)
            for n, r in f.nutrients.items()
        }))
    goals = evaluate_day(
        eaten, _fruit_veg(foods),
        targets["kcal"] if targets else None, targets["protein_g"] if targets else None,
        adult=adult_references(targets),
    )
    e = goals.energy
    return {
        "plate": plate_json(plate(foods)),
        "goals": {
            "withheld": targets["withheld"] if targets else None,
            "energy": {
                "eaten": dec(e.eaten), "target": dec(e.target), "left": dec(e.left),
                "sure": e.sure,
            },
            "lines": [
                {
                    "key": x.key, "kind": x.kind, "unit": x.unit, "target": dec(x.target),
                    "lower": dec(x.lower), "upper": dec(x.upper), "left": dec(x.left),
                    "status": x.status, "sure": x.sure,
                }
                for x in goals.lines
            ],
        },
    }


def day_view(conn: Connection, day: date) -> dict[str, Any]:
    """The logged day, each food with its kind, and the picture of it."""
    view = get_day(conn, day)
    items = load_items(conn, [day])
    kinds = {i["item_id"]: {"group": i["group"], "family": family(i["group"])} for i in items}
    for meal in view["meals"]:
        meal["items"] = [{**item, **kinds[item["item_id"]]} for item in meal["items"]]
    return {**view, **picture(items, targets_or_none(conn, day))}


def try_foods(
    engine: Engine, day: date, foods: Sequence[AddItemIn], oid: str, now: datetime
) -> dict[str, Any]:
    """The day as it would be with these foods. They are logged for real, read back, then
    rolled back, so what is shown cannot differ from what adding them gives."""
    with engine.connect() as conn, conn.begin() as trial:
        generation = require_generation(conn, oid)
        meal_id = create_meal(conn, day, "snack", generation)
        fresh = {
            add_item(conn, meal_id, f"try-{uuid4()}", food, generation, now)["item_id"]
            for food in foods
        }
        tried = picture(load_items(conn, [day]), targets_or_none(conn, day), fresh=fresh)
        trial.rollback()
    return tried
