"""How often would the trial in docs/trial.md give a wrong answer?

Made-up people log 28 days. Some never change; others move part of the way to the food guide after
week 1. For each trial design: how often it says "pass" when nothing changed, and how often it
catches a real change. The people are invented (habits drawn evenly from wide ranges, less fruit
and vegetables at weekends), so these are rough rates, not a promise. No database.

Usage: python -m evals.trial.simulate [people]
"""

from __future__ import annotations

import random
import sys
from collections.abc import Callable, Sequence

from evals.trial.measure import LINES, MAX_CHANCE, MIN_GAIN, chance, parts, score

Days = list[list[float]]
# Chance of the food on a day, lowest and highest habit, and the grams when it is eaten.
_HABITS = {
    "pulses": (0, 0.25, 1), "fish": (0, 0.3, 1), "wholegrain": (0, 0.7, 1), "nuts": (0, 0.4, 1),
    "processed_meat": (0, 0.5, 60), "red_meat": (0, 0.5, 130), "sugary_drinks": (0, 0.6, 250),
}
_GOAL = {"pulses": 0.35, "fish": 0.35, "wholegrain": 1, "nuts": 1, "processed_meat": 0.2,
         "red_meat": 0.3, "sugary_drinks": 0.3, "fruit_veg": 450}


def person(rng: random.Random, change: float) -> list[Days]:
    """Four weeks of complete days, 5 to 7 a week. ``change``: how far to the goal after week 1."""
    habit = {k: rng.uniform(low, high) for k, (low, high, _) in _HABITS.items()}
    habit["fruit_veg"] = rng.uniform(100, 400)
    weeks = []
    for w in range(4):
        now = {k: v + change * (_GOAL[k] - v) if w and _better(k, v) else v
               for k, v in habit.items()}
        week = []
        for d in range(7):
            day = {k: float(amount) if rng.random() < now[k] else 0.0
                   for k, (_, _, amount) in _HABITS.items()}
            day["oily_fish"] = day["fish"] if rng.random() < 0.5 else 0.0
            weekend = 0.7 if d > 4 else 1.0
            day["fruit_veg"] = max(0.0, rng.gauss(now["fruit_veg"], 120)) * weekend
            week.append([day[x.key] for x in LINES])
        for _ in range(rng.randint(0, 2)):
            week.pop(rng.randrange(len(week)))
        weeks.append(week)
    return weeks


def _better(key: str, habit: float) -> bool:
    reach = next(x.kind for x in LINES if x.key == key) == "reach"
    return habit < _GOAL[key] if reach else habit > _GOAL[key]


def _met(days: Days) -> int:
    return sum(p == 1 for p in parts(days))


def _shuffled(before: Days, after: Days) -> bool:
    return (score(after) - score(before) >= MIN_GAIN
            and chance(before, after, shuffles=300) <= MAX_CHANCE)


DESIGNS: dict[str, Callable[[Sequence[Days]], bool]] = {
    "more lines met, week 4 against 1": lambda w: _met(w[3]) > _met(w[0]),
    "shuffle test, week 4 against 1": lambda w: _shuffled(w[0], w[3]),
    "shuffle test, weeks 3-4 against 1": lambda w: _shuffled(w[0], w[2] + w[3]),
    "shuffle test, weeks 2-4 against 1": lambda w: _shuffled(w[0], w[1] + w[2] + w[3]),
}


def main(people: int = 400) -> None:
    for change in (0, 0.25, 0.5, 0.75):
        rng = random.Random(5)
        group = [person(rng, change) for _ in range(people)]
        gain = sum(score(w[2] + w[3]) - score(w[0]) for w in group) / people
        print(f"{change:.0%} of the way to the guide (average gain {gain:+.1f} points)")
        for name, passes in DESIGNS.items():
            print(f"  {name:<34} says better: {sum(map(passes, group)) / people:.0%}")


if __name__ == "__main__":
    main(*(int(a) for a in sys.argv[1:]))
