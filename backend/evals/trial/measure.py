"""Did four weeks with the app change what was eaten? The rules are in docs/trial.md.

Week 1 (food only logged) against weeks 3 and 4, on complete days only. Reads the log in
DATABASE_URL, writes nothing, and prints totals only: no food names, no weights.

Usage, with the four Mondays (a week lost to illness is left out):
    python -m evals.trial.measure 2027-01-04 2027-01-11 2027-01-18 2027-01-25
"""

from __future__ import annotations

import random
import sys
from collections.abc import Iterable, Sequence
from datetime import date, timedelta

import sqlalchemy as sa

from app.coach.factsheet import complete_set, guide_items, load_items
from app.config import get_settings
from app.db.engine import make_engine
from app.domain.food_groups import FoodGroup
from app.domain.food_guide import GuideItem, days_brought, evaluate_guide
from app.services.logging import meal, meal_item

LINES = evaluate_guide([], set())
_A_DAY = [float(x.target) if x.unit == "g_per_day" else float(x.target) / 7 for x in LINES]

MIN_COMPLETE_DAYS = 5  # a week
MIN_GAIN = 1.0  # points of 9
MAX_CHANCE = 0.05
MAX_UNKNOWN_GAP = 0.10


def day_vectors(items: Sequence[GuideItem], complete: Iterable[date]) -> dict[date, list[float]]:
    """What each complete day brought to each line of the food guide."""
    days = sorted(complete)
    brought = days_brought(items, days)
    return {d: [float(brought[x.key][n].amount) for x in LINES] for n, d in enumerate(days)}


def parts(days: Sequence[Sequence[float]]) -> list[float]:
    """Each line from 0 to 1. Averages per day, so 5 complete days and 7 compare fairly."""
    out = []
    for line, target, amounts in zip(LINES, _A_DAY, zip(*days, strict=True), strict=True):
        # Rounded: 7 x (1/7) is a hair under 1.
        got = round(sum(amounts) / len(days) / target, 9)
        out.append(min(1.0, got) if line.kind == "reach" else 1.0 if got <= 1 else 1 / got)
    return out


def score(days: Sequence[Sequence[float]]) -> float:
    return sum(parts(days))


def chance(before: Sequence[Sequence[float]], after: Sequence[Sequence[float]],
           shuffles: int = 2000, seed: int = 1) -> float:
    """How often the same days, dealt out at random, show a gain at least this large."""
    gain = score(after) - score(before)
    pool, n, rng, hits = [*before, *after], len(before), random.Random(seed), 0
    for _ in range(shuffles):
        rng.shuffle(pool)
        hits += score(pool[n:]) - score(pool[:n]) >= gain - 1e-9
    return (hits + 1) / (shuffles + 1)


def unknown_share(items: Iterable[GuideItem], days: Iterable[date]) -> float:
    """Logged foods the guide cannot place: no group, or a mixed dish."""
    wanted = set(days)
    mine = [i for i in items if i.day in wanted]
    return sum(i.group in (None, FoodGroup.DISH) for i in mine) / len(mine) if mine else 0.0


def verdict(complete: Sequence[int], gain: float, chance: float,
            unknown: tuple[float, float]) -> str:
    if min(complete) < MIN_COMPLETE_DAYS:
        return f"NO ANSWER: a week has under {MIN_COMPLETE_DAYS} complete days (also fails 'usable')"
    if abs(unknown[0] - unknown[1]) > MAX_UNKNOWN_GAP:
        return "NO ANSWER: foods the guide cannot place were not logged equally in both periods"
    if gain >= MIN_GAIN and chance <= MAX_CHANCE:
        return "PASS: ate closer to the guide, by more than day-to-day luck"
    return "NOT SHOWN: no improvement beyond day-to-day luck"


def trial_weeks(mondays: Sequence[str]) -> list[list[date]]:
    starts = [date.fromisoformat(m) for m in mondays]
    if len(starts) != 4 or any(d.weekday() for d in starts) or starts != sorted(set(starts)):
        raise SystemExit("give the four Mondays of the trial, in order")
    return [[start + timedelta(days=d) for d in range(7)] for start in starts]


def main(mondays: Sequence[str]) -> None:
    weeks = trial_weeks(mondays)
    monday, last = weeks[0][0], weeks[3][-1]
    with make_engine(get_settings().database_url).connect() as conn:
        items = guide_items(load_items(conn, [monday, last]))
        done = complete_set(conn, monday, last)
        idea_days = set(conn.execute(
            sa.select(meal.c.day).join(meal_item, meal_item.c.meal_id == meal.c.id)
            .where(meal.c.day.between(monday, last), meal_item.c.dish.is_not(None))
        ).scalars())
    vectors = day_vectors(items, done)
    by_week = [[vectors[d] for d in week if d in done] for week in weeks]
    for n, (week, days) in enumerate(zip(weeks, by_week, strict=True), 1):
        print(f"week {n}: {len(days)} complete days, "
              f"score {f'{score(days):.1f}' if days else '-'} of 9, "
              f"a dish from the app on {len(idea_days & set(week))} days")
    before, after = by_week[0], by_week[2] + by_week[3]
    if not before or not after:
        print("NO ANSWER: week 1, or weeks 3 and 4, have no complete day")
        return
    for x, b, a in zip(LINES, parts(before), parts(after), strict=True):
        print(f"  {x.key:<15}{b:>5.0%} -> {a:.0%}")
    gain, luck = score(after) - score(before), chance(before, after)
    unknown = (unknown_share(items, done & set(weeks[0])),
               unknown_share(items, done & set(weeks[2] + weeks[3])))
    print(f"lines fully met: {sum(p == 1 for p in parts(before))} -> "
          f"{sum(p == 1 for p in parts(after))}; gain {gain:+.1f} points; "
          f"by luck alone in {luck:.1%} of shuffles; "
          f"foods the guide cannot place {unknown[0]:.0%} -> {unknown[1]:.0%}")
    print(verdict([len(days) for days in by_week], gain, luck, unknown))


if __name__ == "__main__":
    main(sys.argv[1:])
