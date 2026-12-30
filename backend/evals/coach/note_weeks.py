"""Synthetic weeks for the weekly note, built from plain foods without a database.

``week`` turns ``{meal: [food, ...]}`` into the ``WeekLog`` the coach works on, through the
real food guide and the real week rules. Amounts of protein, sugars and so on are typical
values for the food, for tests only.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date, timedelta
from decimal import Decimal as D

from app.domain.coach_brief import WeekLog
from app.domain.day_state import DayItem
from app.domain.day_status import DayStatus
from app.domain.food_groups import FoodGroup as G
from app.domain.food_guide import GuideItem, evaluate_guide
from app.domain.item_calc import ItemNutrient
from app.domain.values import Nutrient as N
from app.domain.values import Qualifier, Range
from app.domain.week_rules import WeekDay, evaluate_week, iso_week_of

MONDAY = date(2026, 11, 2)
_ORDER = (N.ENERGY_KCAL, N.PROTEIN, N.SUGARS, N.SALT, N.FIBRE, N.SATURATED_FAT)
# name: group, unit, usual amount, then per 100: kcal, protein, sugars, salt, fibre, saturated fat
FOODS: dict[str, tuple] = {
    "Orange juice": (G.JUICE, "ml", 330, 45, 0.7, 9.5, 0, 0.2, 0),
    "Cola": (G.SUGARY_DRINK, "ml", 330, 42, 0, 10.6, 0, 0, 0),
    "Ham, cooked": (G.PROCESSED_MEAT, "g", 60, 120, 20, 1, 2, 0, 1.5),
    "Beef, minced steak, 15% fat, raw": (G.RED_MEAT, "g", 150, 210, 19, 0, 0.2, 0, 6),
    "Chicken, breast, raw": (G.POULTRY, "g", 150, 110, 23, 0, 0.1, 0, 0.4),
    "Salmon, cooked": (G.OILY_FISH, "g", 130, 200, 23, 0, 0.1, 0, 2.5),
    "Tuna, canned in brine, drained": (G.FISH, "g", 80, 115, 26, 0, 0.9, 0, 0.2),
    "Lentil, cooked": (G.PULSES, "g", 180, 115, 10, 0.5, 0.01, 8, 0.1),
    "Bread, baguette": (G.STARCH, "g", 80, 280, 9, 3, 1.4, 3.5, 0.3),
    "Bread, wholemeal": (G.WHOLEGRAIN, "g", 80, 250, 9.5, 3, 1.2, 7, 0.3),
    "Pasta, cooked": (G.STARCH, "g", 200, 150, 5, 0.6, 0.01, 2, 0.1),
    "Apple, raw": (G.FRUIT_VEG, "g", 150, 54, 0.3, 11, 0, 2.4, 0),
    "Tomato, raw": (G.FRUIT_VEG, "g", 120, 19, 0.9, 2.5, 0.01, 1.2, 0),
    "Carrot, raw": (G.FRUIT_VEG, "g", 100, 40, 0.8, 5, 0.1, 2.7, 0),
    "Walnut, kernel, dried": (G.NUTS, "g", 20, 700, 16, 3, 0, 6.7, 6.3),
    "Egg, hard-boiled": (G.EGGS, "g", 100, 134, 13.5, 0.5, 0.3, 0, 2.6),
    "Yogurt, plain": (G.DAIRY, "g", 125, 60, 4, 0, 0.1, 0, 1),
    "Cheese, Comté": (G.DAIRY, "g", 60, 420, 27, 0, 0.8, 0, 21),
    "Biscuits, chocolate": (G.SWEET, "g", 60, 490, 6, 38, 0.6, 3, 13),
    "Soup, instant": (G.OTHER, "g", 300, 35, 1, 2, 0.9, 0.5, 0.3),
}
MEALS = ("breakfast", "lunch", "dinner", "snack")


def _item(day: date, meal: str, name: str, amount: D, item_id: int) -> dict:
    group, unit, _, *per_100 = FOODS[name]
    return {
        "day": day, "meal_type": meal, "meal_id": day.toordinal() * 10 + MEALS.index(meal),
        "item_id": item_id, "product_id": list(FOODS).index(name) + 1, "name": name,
        "nutrients": {n: ItemNutrient(True, Range.point(D(str(v)) * amount / 100), Qualifier.NONE)
                      for n, v in zip(_ORDER, per_100, strict=True)},
        "amount": Range.point(amount), "unit": unit, "group": group,
        "unresolved_for": frozenset(),
    }


def week(
    meals: Mapping[str, Iterable[str]] | Mapping[int, Mapping[str, Iterable[str]]],
    *, weeks_ago: int = 0, days_logged: int = 7, kcal: int = 2000, protein: int = 110,
) -> WeekLog:
    """``meals`` is one day for every day, or a day of its own per weekday (0 is Monday).
    A food is its name, or "name x 2" for a double amount."""
    monday = MONDAY - timedelta(weeks=weeks_ago)
    days = tuple(monday + timedelta(days=i) for i in range(7))
    by_day = meals if all(isinstance(k, int) for k in meals) else dict.fromkeys(range(7), meals)
    items: list[dict] = []
    for i, day in enumerate(days[:days_logged]):
        for meal, foods in by_day.get(i, {}).items():
            for food in foods:
                name, _, times = food.partition(" x ")
                items.append(_item(day, meal, name, D(FOODS[name][2]) * D(times or 1), len(items)))
    complete = frozenset(days[:days_logged])
    guide = evaluate_guide(
        [GuideItem(x["day"], x["meal_id"], x["name"], x["group"], x["amount"]) for x in items],
        set(complete),
    )
    facts = evaluate_week(iso_week_of(monday), [
        WeekDay(d, DayStatus.COMPLETE,
                tuple(DayItem(x["name"], x["nutrients"], frozenset()) for x in items if x["day"] == d),
                kcal, protein)
        for d in sorted(complete)
    ], [])
    return WeekLog(
        days=days, complete=complete, items=items, guide={g.key: g for g in guide},
        facts={f.rule: {"id": f.id, "rule": f.rule, "claim": f.claim, "values": f.values,
                        "days": [d.isoformat() for d in f.days], "card_id": None, "swaps": []}
               for f in facts},
    )


__all__ = ["FOODS", "MONDAY", "week"]
