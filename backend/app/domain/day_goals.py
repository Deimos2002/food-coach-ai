"""One day against its goals: three to reach, three to stay under (docs/design/plate-look.md).

The figures are what the log proves (the lower end), rounded as they are shown so that they add
up on screen. ``sure`` says whether the day could hold noticeably more: a food whose value is
unknown, or a wide range. A trace is known to be tiny, so it does not count as unsure.

Pure: no I/O. Decimal only.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from app.domain.day_state import DayItem
from app.domain.food_guide import FRUIT_VEG_G
from app.domain.values import Nutrient, Qualifier, Range
from app.domain.week_rules import (
    FIBRE_TARGET_G,
    KCAL_PER_G_FAT,
    SALT_THRESHOLD_G,
    SATURATED_ENERGY_SHARE,
    SUGARS_THRESHOLD_G,
)

ZERO = Decimal(0)
_WIDE = Decimal("0.1")  # of the target


@dataclass(frozen=True)
class GoalLine:
    key: str
    kind: str  # "reach" | "limit"
    unit: str
    target: Decimal | None  # None: needs a profile
    lower: Decimal
    upper: Decimal | None  # None: a food's value is unknown
    left: Decimal | None
    status: str  # reach: met | open; limit: over | open
    sure: bool


@dataclass(frozen=True)
class Energy:
    eaten: Decimal
    target: Decimal | None
    left: Decimal | None
    sure: bool


@dataclass(frozen=True)
class DayGoals:
    energy: Energy
    lines: tuple[GoalLine, ...]


def saturated_fat_g(kcal: Decimal | int) -> Decimal:
    """The most saturated fat a day of ``kcal`` calories should hold, in grams."""
    return Decimal(kcal) * SATURATED_ENERGY_SHARE / KCAL_PER_G_FAT


def known_total(items: Sequence[DayItem], nutrient: Nutrient) -> Range:
    """What is known, and an upper end only when nothing is missing."""
    lower = upper = ZERO
    complete = True
    for item in items:
        value = item.nutrients.get(nutrient)
        if value is None or not value.known or value.range is None:
            complete = False
            continue
        lower += value.range.lower
        if value.range.upper is None:  # a trace is tiny; any other open end is not known
            complete = complete and value.qualifier is Qualifier.TRACE
        upper += value.range.lower if value.range.upper is None else value.range.upper
        complete = complete and nutrient not in item.unresolved_for
    return Range(lower, upper if complete else None)


def is_sure(amount: Range, target: Decimal | None) -> bool:
    """Is what is known also about what there was? Not when a value is missing or the range is wide."""
    return amount.upper is not None and (
        amount.upper - amount.lower <= (amount.upper if target is None else target) * _WIDE)


def _line(
    key: str, kind: str, amount: Range, target: Decimal | None, step: str = "1"
) -> GoalLine:
    lower = amount.lower.quantize(Decimal(step))
    upper = None if amount.upper is None else amount.upper.quantize(Decimal(step))
    if target is None:
        return GoalLine(key, kind, "g", None, lower, upper, None, "open", False)
    passed = amount.lower >= target if kind == "reach" else amount.lower > target
    shown = target.quantize(Decimal(1))
    return GoalLine(
        key, kind, "g", shown, lower, upper, max(shown - lower, ZERO),
        ("met" if kind == "reach" else "over") if passed else "open",
        is_sure(amount, target),
    )


def evaluate_day(
    items: Sequence[DayItem], fruit_veg: Range, kcal: int | None, protein: int | None,
    *, adult: bool = True,
) -> DayGoals:
    """``items``: the day's foods, with sugars already without milk sugar. ``fruit_veg``: grams
    of fruit and vegetables; its upper end adds the foods that might be some. The references
    are those of adults: for a minor (``adult`` False) the amounts stand without a goal."""
    energy = known_total(items, Nutrient.ENERGY_KCAL)
    middle = energy.lower if energy.upper is None else (energy.lower + energy.upper) / 2
    eaten = (middle / 10).quantize(Decimal(1)) * 10
    target = None if kcal is None else Decimal(kcal)
    return DayGoals(
        Energy(eaten, target, None if target is None else max(target - eaten, ZERO),
               energy.upper is not None),
        (
            _line("fruit_veg", "reach", fruit_veg, FRUIT_VEG_G if adult else None),
            _line("fibre", "reach", known_total(items, Nutrient.FIBRE),
                  FIBRE_TARGET_G if adult else None),
            _line("protein", "reach", known_total(items, Nutrient.PROTEIN),
                  None if protein is None else Decimal(protein)),
            _line("sugars", "limit", known_total(items, Nutrient.SUGARS),
                  SUGARS_THRESHOLD_G if adult else None),
            _line("saturated_fat", "limit", known_total(items, Nutrient.SATURATED_FAT),
                  None if kcal is None else saturated_fat_g(kcal)),
            _line("salt", "limit", known_total(items, Nutrient.SALT),
                  SALT_THRESHOLD_G if adult else None, "0.1"),
        ),
    )
