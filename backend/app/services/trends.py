"""The last weeks side by side: the food guide, and four daily averages.

Averages use complete days only. A week without one has none: a gap, never a zero.
``changes`` compares the first four weeks that have some with the last four.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy.engine import Connection

from app.coach.factsheet import complete_set, guide_items, guide_json, load_items
from app.domain.changes import change
from app.domain.day_goals import evaluate_day, known_total
from app.domain.day_state import DayItem
from app.domain.food_guide import evaluate_guide
from app.domain.values import Nutrient, Range
from app.domain.week_rules import iso_week_of
from app.services.day_picture import targets_or_none
from app.services.logging import dec

_AVERAGES = {
    Nutrient.FIBRE: "1", Nutrient.SUGARS: "1", Nutrient.SATURATED_FAT: "1", Nutrient.SALT: "0.1",
}


def _daily(days: list[list[DayItem]], nutrient: Nutrient) -> list[Decimal]:
    """Each day's amount, without the days where a food's value is not known."""
    totals = (known_total(day, nutrient) for day in days)
    return [(t.lower + t.upper) / 2 for t in totals if t.upper is not None]


def _changes(weeks: list[tuple[date, list[list[DayItem]]]]) -> dict[str, Any]:
    """``weeks``: the complete days of each week that has some, oldest first."""
    side = min(4, len(weeks) // 2)
    before = [day for _, days in weeks[:side] for day in days]
    after = [day for _, days in weeks[len(weeks) - side:] for day in days]
    found = {n.value: c for n in _AVERAGES if (c := change(_daily(before, n), _daily(after, n)))}
    return {"since": weeks[0][0].isoformat() if found else None, "changes": found}


def trends(conn: Connection, today: date, weeks: int) -> dict[str, Any]:
    monday = today - timedelta(days=today.weekday() + 7 * (weeks - 1))
    last = monday + timedelta(days=7 * weeks - 1)
    items = load_items(conn, [monday, last])
    complete = complete_set(conn, monday, last)
    out = []
    by_day: list[tuple[date, list[list[DayItem]]]] = []
    for n in range(weeks):
        start = monday + timedelta(days=7 * n)
        end = start + timedelta(days=6)
        mine = [i for i in items if start <= i["day"] <= end]
        done = {d for d in complete if start <= d <= end}
        days = [[DayItem(i["name"], i["nutrients"], i["unresolved_for"])
                 for i in mine if i["day"] == d] for d in sorted(done)]
        full = [item for day in days for item in day]
        if done:
            by_day.append((start, days))
        out.append({
            "iso_week": iso_week_of(start), "start": start.isoformat(),
            "logged": bool(mine), "complete_days": len(done),
            "guide": [guide_json(x) for x in evaluate_guide(guide_items(mine), done)],
            "averages": None if not done else {
                nutrient.value: {
                    "lower": dec((total.lower / len(done)).quantize(Decimal(step))),
                    "sure": total.upper is not None,
                }
                for nutrient, step in _AVERAGES.items()
                if (total := known_total(full, nutrient))
            },
        })
    targets = targets_or_none(conn, today)
    lines = evaluate_day([], Range.point(Decimal(0)), targets["kcal"] if targets else None, None)
    goal = {x.key: dec(x.target) for x in lines.lines}
    return {"weeks": out, "targets": {n.value: goal[n.value] for n in _AVERAGES},
            **_changes(by_day)}
