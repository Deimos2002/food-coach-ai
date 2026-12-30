"""Calories and protein for a day, and who the app does not work them out for.

The formula fits healthy adults. For a minor, for measurements that cannot be right, and for a
weight loss that would be unsafe, the number is withheld with the reason (``withheld``); the log
goes on working without it. The cut-offs are the app's own cautious choice, not medical advice,
and no nutrition professional has reviewed them yet:

- under 18: the needs of growth are not in the formula;
- losing: not under a body mass index of 20, or of 22 from the age of 70, where French guidance
  (HAS, 2021) already speaks of undernutrition; never under 1,200 kcal a day (women) or 1,500
  (men);
- any goal: never under 1,000 kcal a day.
"""

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal


@dataclass(frozen=True)
class Profile:
    sex: Literal["male", "female"]
    birth_year: int
    height_cm: Decimal
    activity: Decimal
    goal: Literal["lose", "maintain", "gain"]
    pace_pct_per_week: Decimal


@dataclass(frozen=True)
class Targets:
    maintenance_kcal: int | None
    kcal: int | None
    protein_g: int | None
    withheld: str | None = None  # why there is no ``kcal``
    floor: bool = False  # ``kcal`` was raised to the least the app suggests


ADULT_AGE = 18
PROTEIN_PER_KG = Decimal("1.8")
PROTEIN_REFERENCE_PER_KG = Decimal("0.83")  # EFSA, adults
_LEAST_KCAL = 1000
_LEAST_KCAL_TO_LOSE = {"female": 1200, "male": 1500}
_LEAST_BMI_TO_LOSE, _LEAST_BMI_TO_LOSE_AT_70 = 20, 22
_POSSIBLE_BMI = (13, 70)
_ASK = "Ask a doctor or a dietitian."
FOR_ADULTS = f"The app's targets are for adults: under {ADULT_AGE}, needs depend on growth. {_ASK}"


def is_minor(birth_year: int, today: date) -> bool:
    """Only the year of birth is known, so the year someone turns 18 still counts as one."""
    return today.year - birth_year <= ADULT_AGE


def resting_kcal(p: Profile, trend_kg: Decimal, today: date) -> Decimal:
    """Mifflin-St Jeor."""
    return (
        Decimal(10) * trend_kg
        + Decimal("6.25") * p.height_cm
        - Decimal(5) * (today.year - p.birth_year)
        + (Decimal(5) if p.sex == "male" else Decimal(-161))
    )


def compute_targets(
    p: Profile, trend_kg: Decimal, today: date, maintenance: Decimal | None = None
) -> Targets:
    """``maintenance`` replaces the formula's when it was learned from the log."""
    bmi = trend_kg / (p.height_cm / 100) ** 2
    if is_minor(p.birth_year, today):
        return Targets(None, None, None, FOR_ADULTS)
    if not _POSSIBLE_BMI[0] <= bmi <= _POSSIBLE_BMI[1]:
        return Targets(None, None, None, "Your height and weight do not fit together. Check them both.")
    if maintenance is None:
        maintenance = resting_kcal(p, trend_kg, today) * p.activity
    pace = min(p.pace_pct_per_week, Decimal(1))
    delta = min(
        pace / Decimal(100) * trend_kg * Decimal(7700) / Decimal(7), maintenance * Decimal("0.25")
    )
    kcal = maintenance
    withheld, floor = None, False
    if p.goal == "lose":
        kcal -= delta
        old = today.year - p.birth_year >= 70
        least = _LEAST_KCAL_TO_LOSE[p.sex]
        if bmi < (_LEAST_BMI_TO_LOSE_AT_70 if old else _LEAST_BMI_TO_LOSE):
            withheld = f"Your weight is already low for your height, so the app gives no target to lose more. {_ASK}"
        elif least >= maintenance:
            withheld = f"Losing weight would take less than {least} kcal a day, the least the app suggests. {_ASK}"
        elif kcal < least:
            kcal, floor = Decimal(least), True
    elif p.goal == "gain":
        kcal += delta
    if withheld is None and kcal < _LEAST_KCAL:
        withheld = f"The result is under {_LEAST_KCAL} kcal a day, too low for the app to suggest. {_ASK}"
    return Targets(
        _whole(maintenance), None if withheld else _whole(kcal), _whole(PROTEIN_PER_KG * trend_kg),
        withheld, floor,
    )


def _whole(d: Decimal) -> int:
    return int(d.quantize(Decimal(1), rounding=ROUND_HALF_UP))
