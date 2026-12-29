"""What to eat next: ranks dishes by what the day and the week still miss (France-first design).

Every point comes from something the app already counts: the food guide lines, fibre, protein,
the calories left for this meal, and the salt, saturated fat and sugar it would add. Each reason
shown is one of those numbers. The weights are a judgement, kept in one place below.

Pure: no I/O. Decimal only.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.domain.food_groups import FoodGroup as G
from app.domain.food_guide import FRUIT_VEG_G, GuideItem, evaluate_guide
from app.domain.values import Nutrient, Range
from app.domain.week_rules import FIBRE_TARGET_G, SALT_THRESHOLD_G, SUGARS_THRESHOLD_G

D = Decimal
MEALS = ("breakfast", "lunch", "snack", "dinner")
_SHARE = {"breakfast": D("0.25"), "lunch": D("0.35"), "snack": D("0.10"), "dinner": D("0.30")}
_SCALES = (D(1), D("1.25"), D("1.5"), D("0.75"))
_MAINS = (G.PULSES, G.OILY_FISH, G.FISH, G.POULTRY, G.RED_MEAT, G.PROCESSED_MEAT, G.EGGS)
_LABEL = {
    "pulses": "Pulses", "fish": "Fish", "oily_fish": "Oily fish",
    "wholegrain": "Wholegrain", "nuts": "Nuts",
}


@dataclass(frozen=True)
class DishFood:
    name: str
    group: G | None
    grams: Decimal
    nutrients: Mapping[Nutrient, Range | None]  # of those grams; sugars without milk sugar


@dataclass(frozen=True)
class Dish:
    id: int
    name: str
    foods: tuple[DishFood, ...]
    totals: Mapping[Nutrient, Range | None]  # None is unknown
    notes: tuple[str, ...] = ()  # what the food rules ask for, such as the kind of meat to buy


@dataclass(frozen=True)
class Need:
    day: date
    kcal: Decimal | None  # what fits this meal; None without a calorie target
    fat_limit: Decimal | None  # saturated fat for the day
    protein_left: Decimal | None
    eaten: Mapping[Nutrient, Decimal]  # today so far, lower bounds
    week: Sequence[GuideItem]  # the week so far, today included
    recent: frozenset[str] = frozenset()  # dishes eaten in the last days


@dataclass(frozen=True)
class Suggestion:
    dish: Dish
    scale: Decimal
    kcal: Decimal
    score: Decimal
    reasons: tuple[str, ...]
    cautions: tuple[str, ...]


def meal_kcal(
    target: Decimal, eaten: Decimal, meal: str, done: frozenset[str] = frozenset()
) -> Decimal:
    """This meal's share of what is left, by the meals still to come. `done`: meals already
    logged or skipped, which need nothing kept for them."""
    to_come = [m for m in MEALS[MEALS.index(meal):] if m == meal or m not in done]
    left = max(target - eaten, D(0))
    return left * _SHARE[meal] / sum(_SHARE[m] for m in to_come)


def _n(x: Decimal, step: str = "1") -> str:
    return f"{x.quantize(D(step)):f}"


def _high(dish: Dish, nutrient: Nutrient, scale: Decimal) -> Decimal | None:
    value = dish.totals.get(nutrient)
    return None if value is None or value.upper is None else value.upper * scale


def _low(dish: Dish, nutrient: Nutrient, scale: Decimal) -> Decimal:
    value = dish.totals.get(nutrient)
    return D(0) if value is None else value.lower * scale


def judge(dish: Dish, need: Need) -> Suggestion | None:
    """One dish against the need. None when its calories are not known."""
    one = _high(dish, Nutrient.ENERGY_KCAL, D(1))
    if not one:
        return None
    scale = D(1) if not need.kcal else min(_SCALES, key=lambda s: (abs(one * s - need.kcal)))
    kcal = one * scale
    score, reasons, cautions = D(0), [], []

    added = [GuideItem(need.day, -1, dish.name, f.group, Range.point(f.grams * scale))
             for f in dish.foods]
    before = {x.key: x for x in evaluate_guide(need.week, set())}
    after = {x.key: x for x in evaluate_guide([*need.week, *added], set())}
    days_left = 7 - need.day.weekday()
    for key in ("oily_fish", "fish", "pulses"):
        a, b = after[key], before[key]
        if b.lower < b.target and a.lower > b.lower:
            urgency = min((b.target - b.lower) / days_left, D(1))
            score += 2 + 2 * urgency
            reasons.append(f"{_LABEL[key]}: makes {_n(a.lower)} of {_n(a.target)} this week.")
    for key, points in (("wholegrain", D("1.5")), ("nuts", D(1))):
        if after[key].lower > before[key].lower:
            score += points
            reasons.append(f"{_LABEL[key]} for today.")
    for key in ("processed_meat", "red_meat"):
        if after[key].lower > before[key].lower:
            score -= 2 if key == "processed_meat" else 1
            if after[key].lower > after[key].target:
                score -= 3
                cautions.append(
                    f"Would pass the {_n(after[key].target)} g a week limit for "
                    f"{key.replace('_', ' ')}."
                )

    greens = sum((f.grams * scale for f in dish.foods if f.group is G.FRUIT_VEG), D(0))
    had = sum((i.grams.lower for i in need.week
               if i.day == need.day and i.group is G.FRUIT_VEG), D(0))
    if greens and had < FRUIT_VEG_G:
        score += min(greens, FRUIT_VEG_G - had) / FRUIT_VEG_G * 4
        reasons.append(f"{_n(greens)} g of fruit and vegetables (goal: 400 g a day).")
    fibre = _low(dish, Nutrient.FIBRE, scale)
    score += min(fibre, D(15)) / FIBRE_TARGET_G * 4
    if fibre >= 6:
        reasons.append(f"{_n(fibre)} g of fibre (goal: 30 g a day).")
    protein = _low(dish, Nutrient.PROTEIN, scale)
    if need.protein_left is None or need.protein_left > 0:
        score += min(protein, D(30)) / 30
        if protein >= 20:
            reasons.append(f"{_n(protein)} g of protein.")
    if need.kcal:
        score -= min(abs(kcal - need.kcal) / need.kcal * 3, D(3))

    for nutrient, limit, what in (
        (Nutrient.SALT, SALT_THRESHOLD_G, "salt"),
        (Nutrient.SATURATED_FAT, need.fat_limit, "saturated fat"),
        (Nutrient.SUGARS, SUGARS_THRESHOLD_G, "sugar"),
    ):
        amount = _high(dish, nutrient, scale)
        if amount is None:
            cautions.append(f"Its {what} is not fully known.")
            continue
        if limit is None:
            continue
        score -= amount / limit * 2
        so_far = need.eaten.get(nutrient, D(0))
        if so_far + amount > limit:
            score -= 2
            cautions.append(
                f"{_n(amount, '0.1')} g of {what}: with today's {_n(so_far, '0.1')} g, that "
                f"passes {_n(limit)} g."
            )
    if dish.name in need.recent:
        score -= 3
    return Suggestion(dish, scale, kcal, score, tuple(reasons), tuple(cautions))


def _main(dish: Dish) -> G | None:
    return next((g for g in _MAINS if any(f.group == g for f in dish.foods)), None)


def suggest(dishes: Sequence[Dish], need: Need, count: int = 3) -> list[Suggestion]:
    """The best ``count`` dishes, preferring a different main food each time."""
    left = sorted(
        (s for d in dishes if (s := judge(d, need))), key=lambda s: (-s.score, s.dish.id)
    )
    out: list[Suggestion] = []
    while left and len(out) < count:
        seen = {_main(s.dish) for s in out} - {None}
        # A second dish with the same main food has to be clearly better to be shown.
        best = max(left, key=lambda s: s.score - (2 if _main(s.dish) in seen else 0))
        out.append(best)
        left.remove(best)
    return out
