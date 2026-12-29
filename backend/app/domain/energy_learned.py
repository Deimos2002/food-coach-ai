"""Maintenance energy learned from the user's own log and weight (France-first design).

Over the four weeks before the current ISO week:

    maintenance = average logged intake - weight slope (kg/day) x 7700 kcal/kg

It is measured on the user's own logging scale. Someone who always logs 10% too little gets a
maintenance 10% lower, so the target still does what it says.

That estimate is noisy, so it is averaged with the formula, each weighted by its precision.
The formula's own error is taken as 400 kcal (one standard deviation): MacroFactor reports
static formulas within 250 kcal of the truth for 46.7% of its users and within 500 kcal for
79.1%, which is what a 400 kcal deviation gives. Little data moves the target a little; a
month of steady logging moves it most of the way.

The result is fixed for a whole ISO week, so a target does not move during the day it is used.

Pure: Decimal only, no I/O.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

KCAL_PER_KG = Decimal(7700)
FORMULA_SD = Decimal(400)
WINDOW_DAYS = 28
MIN_LOGGED_DAYS = 10
MIN_WEIGH_INS = 6
MIN_WEIGHT_SPAN = 14
# Day-to-day body weight moves about this much with water and food, whatever the fit says.
MIN_WEIGHT_NOISE = Decimal("0.4")
MIN_INTAKE_SD = Decimal(200)
# Physical activity levels an adult can sustain, as multiples of resting energy.
_PAL_RANGE = (Decimal("1.2"), Decimal("2.5"))


@dataclass(frozen=True)
class Learned:
    maintenance: Decimal
    sd: Decimal
    logged_days: int
    weigh_ins: int
    used: bool  # False: not enough data yet, ``maintenance`` is the formula's


def window(day: date) -> tuple[date, date]:
    """The four weeks before the ISO week of ``day``: first and last day, both included."""
    monday = day - timedelta(days=day.weekday())
    return monday - timedelta(days=WINDOW_DAYS), monday - timedelta(days=1)


def _mean(values: Sequence[Decimal]) -> Decimal:
    return sum(values, Decimal(0)) / len(values)


def learn(
    formula: Decimal, resting: Decimal, intake: Mapping[date, Decimal],
    weights: Sequence[tuple[date, Decimal]],
) -> Learned:
    """``intake``: kcal of each complete day in the window. ``weights``: weigh-ins in it."""
    n, m = len(intake), len(weights)
    fallback = Learned(formula, FORMULA_SD, n, m, False)
    if n < MIN_LOGGED_DAYS or m < MIN_WEIGH_INS:
        return fallback
    start = min(d for d, _ in weights)
    xs = [Decimal((d - start).days) for d, _ in weights]
    if max(xs) < MIN_WEIGHT_SPAN:
        return fallback
    ys = [kg for _, kg in weights]
    mx, my = _mean(xs), _mean(ys)
    sxx = sum(((x - mx) ** 2 for x in xs), Decimal(0))
    slope = sum(((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True)), Decimal(0)) / sxx
    residual = sum(
        ((y - my - slope * (x - mx)) ** 2 for x, y in zip(xs, ys, strict=True)), Decimal(0)
    ) / (m - 2)
    slope_var = max(residual, MIN_WEIGHT_NOISE**2) / sxx

    kcal = list(intake.values())
    mean = _mean(kcal)
    spread = sum(((k - mean) ** 2 for k in kcal), Decimal(0)) / (n - 1)
    # Only the days that were not logged make the average uncertain.
    missing = Decimal(WINDOW_DAYS - n) / WINDOW_DAYS
    intake_var = max(spread, MIN_INTAKE_SD**2) / n * missing

    observed = mean - slope * KCAL_PER_KG
    observed_var = intake_var + slope_var * KCAL_PER_KG**2
    precision, prior = 1 / observed_var, 1 / FORMULA_SD**2
    blended = (observed * precision + formula * prior) / (precision + prior)
    low, high = (resting * p for p in _PAL_RANGE)
    return Learned(
        min(max(blended, low), high), (1 / (precision + prior)).sqrt(), n, m, True
    )
