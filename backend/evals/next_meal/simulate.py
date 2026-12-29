"""Does following "what to eat next" lead to a week that meets the French food guide?

Plans simulated weeks from the catalogue's own dishes, breakfast to dinner, three ways: always
the first suggestion, a random one of the three shown, and a random dish from the same list.
Reads the catalogue in DATABASE_URL and writes nothing.

This is a simulation: it shows what the ranking does if it is followed, not that people follow it.

Usage: python -m evals.next_meal.simulate [weeks]
"""

from __future__ import annotations

import random
import sys
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from statistics import mean

from app.config import get_settings
from app.db.engine import make_engine
from app.domain.food_guide import GuideItem, evaluate_guide
from app.domain.next_meal import MEALS, Need, judge, meal_kcal, suggest
from app.domain.values import Nutrient as N
from app.domain.values import Range
from app.services.suggestions import dishes

MONDAY = date(2026, 1, 5)
WAYS = ("first", "one of three", "random dish")


def week(options, target: int, way: str, rng: random.Random) -> dict:
    items: list[GuideItem] = []
    eaten_by_day, names = [], []
    for d in range(7):
        day = MONDAY + timedelta(days=d)
        eaten: dict = defaultdict(Decimal)
        for m, meal in enumerate(MEALS):
            need = Need(
                day, meal_kcal(Decimal(target), eaten[N.ENERGY_KCAL], meal),
                Decimal(target) * Decimal("0.12") / 9, Decimal(90) - eaten[N.PROTEIN], eaten,
                items, frozenset(names[-8:]),
            )
            if way == "random dish":
                pick = judge(rng.choice(options[meal]), need)
            else:
                shown = suggest(options[meal], need)
                pick = shown[0] if way == "first" else rng.choice(shown)
            if pick is None:
                continue
            names.append(pick.dish.name)
            items += [GuideItem(day, d * 4 + m, pick.dish.name, g, Range.point(x * pick.scale))
                      for g, x in pick.dish.foods]
            for n, value in pick.dish.totals.items():
                if value is not None:
                    eaten[n] += value.lower * pick.scale
        eaten_by_day.append(eaten)
    lines = evaluate_guide(items, {MONDAY + timedelta(days=d) for d in range(7)})
    return {
        "met": sum(x.lower >= x.target if x.kind == "reach" else x.lower <= x.target for x in lines),
        "missed": [x.key for x in lines
                   if (x.lower < x.target if x.kind == "reach" else x.lower > x.target)],
        "fibre": mean(float(e[N.FIBRE]) for e in eaten_by_day),
        "salt": mean(float(e[N.SALT]) for e in eaten_by_day),
        "kcal_off": mean(abs(float(e[N.ENERGY_KCAL]) - target) for e in eaten_by_day),
        "dishes": len(set(names)),
    }


def main(weeks: int = 40) -> None:
    engine = make_engine(get_settings().database_url)
    with engine.connect() as conn:
        options = {m: dishes(conn, m)[0] for m in MEALS}
    print({m: len(o) for m, o in options.items()}, "dishes allowed by the saved food rules")
    rng = random.Random(11)
    for way in WAYS:
        runs = [week(options, rng.choice((1800, 2100, 2400, 2700)), way, rng) for _ in range(weeks)]
        missed: dict = defaultdict(int)
        for r in runs:
            for key in r["missed"]:
                missed[key] += 1
        print(f"{way:>12}: guide lines met {mean(r['met'] for r in runs):.1f} of 9, "
              f"all 9 in {sum(r['met'] == 9 for r in runs)}/{weeks} weeks, "
              f"fibre {mean(r['fibre'] for r in runs):.0f} g, salt {mean(r['salt'] for r in runs):.1f} g, "
              f"{mean(r['kcal_off'] for r in runs):.0f} kcal from target, "
              f"{mean(r['dishes'] for r in runs):.0f} different dishes, missed {dict(missed)}")


if __name__ == "__main__":
    main(*(int(a) for a in sys.argv[1:]))
