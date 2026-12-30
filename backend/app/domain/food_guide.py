"""The week against the French food guide (mangerbouger.fr, PNNS adults; France-first design).

Every amount is a range. The lower end is what the log proves; the upper end adds what it
cannot rule out: foods without a known group, mixed dishes, and days that are not complete.
So a goal is ``met`` or a limit ``over`` as soon as the lower end says so, while ``not_met``
and ``within`` need the whole week. Anything else is ``open``: "1 of 2 so far".

Pure: no I/O. Decimal only.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.domain.food_groups import FoodGroup as G
from app.domain.values import Range

SOURCE_URL = "https://www.mangerbouger.fr/l-essentiel/les-recommandations-sur-l-alimentation-l-activite-physique-et-la-sedentarite"
FRUIT_VEG_G = Decimal(400)  # a day
GLASS_ML = Decimal(200)  # a day, the app's reading of "one glass"
_UNKNOWN = (None, G.DISH)
# A serving that counts once: about a third of a usual portion, so a garnish does not count.
_SERVING = {
    G.PULSES: Decimal(40), G.FISH: Decimal(40), G.OILY_FISH: Decimal(40), G.NUTS: Decimal(10),
    G.WHOLEGRAIN: Decimal(25),
}


@dataclass(frozen=True)
class GuideItem:
    day: date
    meal_id: int
    name: str
    group: G | None
    grams: Range  # ml for a drink
    approx: bool = False  # a drink logged in grams, read as ml without its density


@dataclass(frozen=True)
class GuideLine:
    key: str
    kind: str  # "reach" | "limit"
    unit: str  # "times" | "days" | "g_per_day" | "g" | "ml"
    target: Decimal
    lower: Decimal
    upper: Decimal | None
    status: str  # reach: met | not_met | open; limit: over | within | open
    foods: tuple[str, ...]
    # Drinks only: the advice is a glass a day, so the week's volume alone cannot clear it.
    days_over: int = 0
    excess: Decimal = Decimal(0)  # what went over a glass, day by day
    approx: bool = False


@dataclass(frozen=True)
class DayMark:
    """What one day brought to one line: grams, meals with a serving, or 1 for a day that counts."""

    day: date
    amount: Decimal
    foods: tuple[str, ...]


# key, kind, unit, target per week (per day for g_per_day), groups
_LINES: tuple[tuple[str, str, str, Decimal, frozenset[G]], ...] = (
    ("fruit_veg", "reach", "g_per_day", FRUIT_VEG_G, frozenset({G.FRUIT_VEG})),
    ("pulses", "reach", "times", Decimal(2), frozenset({G.PULSES})),
    ("fish", "reach", "times", Decimal(2), frozenset({G.FISH, G.OILY_FISH})),
    ("oily_fish", "reach", "times", Decimal(1), frozenset({G.OILY_FISH})),
    ("wholegrain", "reach", "days", Decimal(7), frozenset({G.WHOLEGRAIN})),
    ("nuts", "reach", "days", Decimal(7), frozenset({G.NUTS})),
    ("processed_meat", "limit", "g", Decimal(150), frozenset({G.PROCESSED_MEAT})),
    ("red_meat", "limit", "g", Decimal(500), frozenset({G.RED_MEAT})),
    # One 200 ml glass a day, fruit juice and light drinks included.
    ("sugary_drinks", "limit", "ml", 7 * GLASS_ML, frozenset({G.SUGARY_DRINK, G.JUICE})),
)


def _foods(items: Iterable[GuideItem]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(i.name for i in items))


def _count(items: Sequence[GuideItem], groups: frozenset[G], unit: str) -> set:
    """The meals (or days) holding a real serving of ``groups``."""
    key = (lambda i: i.meal_id) if unit == "times" else (lambda i: i.day)
    totals: dict = {}
    for i in items:
        if i.group in groups:
            totals.setdefault(key(i), Decimal(0))
            totals[key(i)] += i.grams.lower / _SERVING[i.group]
    return {k for k, portions in totals.items() if portions >= 1}


def days_brought(items: Sequence[GuideItem], days: Sequence[date]) -> dict[str, list[DayMark]]:
    """For each line, what each of ``days`` is known to have brought."""
    out: dict[str, list[DayMark]] = {}
    for key, _, unit, _, groups in _LINES:
        marks = []
        for day in days:
            mine = [i for i in items if i.day == day and i.group in groups]
            if unit in ("times", "days"):
                sure = _count(mine, groups, unit)
                mine = [i for i in mine if (i.meal_id if unit == "times" else i.day) in sure]
                amount = Decimal(len(sure))
            else:
                amount = sum((i.grams.lower for i in mine), Decimal(0))
            marks.append(DayMark(day, amount, _foods(mine)))
        out[key] = marks
    return out


def _status(kind: str, target: Decimal, lower: Decimal, upper: Decimal | None) -> str:
    if kind == "reach":
        if lower >= target:
            return "met"
        return "not_met" if upper is not None and upper < target else "open"
    if lower > target:
        return "over"
    return "within" if upper is not None and upper <= target else "open"


def evaluate_guide(items: Sequence[GuideItem], complete: set[date]) -> list[GuideLine]:
    """One line per piece of advice. ``complete`` holds the week's completed days."""
    whole_week = len(complete) == 7
    out: list[GuideLine] = []
    for key, kind, unit, target, groups in _LINES:
        mine = [i for i in items if i.group in groups]
        maybe = [i for i in items if i.group in _UNKNOWN]
        lower: Decimal
        upper: Decimal | None
        if unit == "ml":
            out.append(_drinks_line(key, target, mine, [i for i in maybe if i.group is None], whole_week))
            continue
        if unit == "g_per_day":
            # An average only means something over days logged in full.
            n = len(complete)
            if n == 0:
                lower, upper = Decimal(0), None
            else:
                lower = sum((i.grams.lower for i in mine if i.day in complete), Decimal(0)) / n
                upper = _sum_upper([i for i in (*mine, *maybe) if i.day in complete])
                upper = None if upper is None else upper / n
        elif unit in ("times", "days"):
            sure = _count(items, groups, unit)
            possible = {(i.meal_id if unit == "times" else i.day) for i in (*mine, *maybe)}
            lower = Decimal(len(sure))
            upper = Decimal(len(sure | possible)) if whole_week else None
        else:
            lower = sum((i.grams.lower for i in mine), Decimal(0))
            upper = _sum_upper([*mine, *maybe]) if whole_week else None
        out.append(GuideLine(key, kind, unit, target, lower, upper,
                             _status(kind, target, lower, upper), _foods(mine)))
    return out


def _drinks_line(
    key: str, target: Decimal, mine: list[GuideItem], maybe: list[GuideItem], whole_week: bool
) -> GuideLine:
    """A glass a day at most: a litre on Monday is over it, whatever the rest of the week."""
    lows: dict[date, Decimal] = {}
    for i in mine:
        lows[i.day] = lows.get(i.day, Decimal(0)) + i.grams.lower
    over = [low - GLASS_ML for low in lows.values() if low > GLASS_ML]
    highs = [_sum_upper([i for i in (*mine, *maybe) if i.day == d])
             for d in {i.day for i in (*mine, *maybe)}]
    clear = whole_week and all(high is not None and high <= GLASS_ML for high in highs)
    return GuideLine(
        key, "limit", "ml", target, sum(lows.values(), Decimal(0)),
        _sum_upper([*mine, *maybe]) if whole_week else None,
        "over" if over else "within" if clear else "open", _foods(mine),
        len(over), sum(over, Decimal(0)), any(i.approx for i in mine),
    )


def _sum_upper(items: Iterable[GuideItem]) -> Decimal | None:
    total = Decimal(0)
    for i in items:
        if i.grams.upper is None:
            return None
        total += i.grams.upper
    return total
