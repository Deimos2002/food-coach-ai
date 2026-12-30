"""The numbers the coach may quote, computed once in code (no model arithmetic).

``fact_stats`` turns one fact of the sheet into labelled values: what the week shows
(an average, the highest day, how many days went over and which), what to aim for next
week (``targets``) and what an offered swap changes over the week. The prompt receives
them as ``facts[i].stats`` and the validator recomputes them itself, so a number in the
advice is checked against these labels, not against whatever the model was sent.

Pure: Decimal only, no I/O. Every value is a string, like the rest of the sheet.
"""

from __future__ import annotations

from datetime import date
from decimal import ROUND_FLOOR, Decimal, InvalidOperation
from typing import Any

_WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_SAME = Decimal("0.02")
_DAILY_RULES = ("sugars_daily", "salt_daily")
_AVERAGE_RULES = (
    "energy_vs_target", "protein_vs_target", "fibre_vs_target", "saturated_fat_vs_limit",
)


def _dec(value: Any) -> Decimal | None:
    try:
        d = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return d if d.is_finite() else None


def _s(d: Decimal) -> str:
    text = format(d.normalize(), "f")
    return "0" if text in ("-0", "") else text


def _parse_days(days: Any) -> list[date]:
    out = []
    for d in days or []:
        try:
            out.append(date.fromisoformat(str(d)))
        except ValueError:
            continue
    return sorted(out)


def group_days(days: list[date], logged: list[date]) -> str:
    """How a dietitian names a set of days: "every day", "on weekdays", "at the weekend",
    "on Tuesday", else "on N of M days". Never a list of dates."""
    n, m = len(days), len(logged)
    weekdays = {d.weekday() for d in days}
    if n == 0:
        return ""
    if n == m and m >= 2:
        return "every day"
    if n == 1:
        return f"on {_WEEKDAYS[days[0].weekday()]}"
    if weekdays == {5, 6} and n == 2:
        return "at the weekend"
    if weekdays == {0, 1, 2, 3, 4} and n == 5:
        return "on weekdays"
    return f"on {n} of {m} days"


def _share_pct(share: Any) -> str | None:
    """A share is quoted only when it is exact: [0.46, 0.46] is "46%", [0.00, 0.46] is a
    range the record cannot narrow, so it has no percentage."""
    if not isinstance(share, list | tuple) or len(share) != 2 or share[0] != share[1]:
        return None
    d = _dec(share[0])
    return None if d is None else _s((d * 100).quantize(Decimal(1)))


def _swap_saving(swap: dict, contributors: dict[str, dict]) -> str | None:
    """At least how much of the nutrient the swap saves over the logged days: the
    contributor's recorded lower bound times the per-100 drop of the swap, rounded down."""
    values = swap.get("values") or {}
    before, after = _dec(values.get("from_lower")), _dec(values.get("to_upper"))
    recorded = (contributors.get(swap.get("for")) or {}).get("recorded") or [None]
    amount = _dec(recorded[0])
    if before is None or after is None or amount is None or before <= 0 or after >= before:
        return None
    saving = (amount * (before - after) / before).quantize(Decimal(1), ROUND_FLOOR)
    return _s(saving) if saving >= 1 else None


def fact_stats(fact: dict, sheet: dict) -> dict[str, Any]:
    """Labelled numbers for one fact. Keys are absent when the record cannot give them."""
    values = fact.get("values") or {}
    claim, rule = fact.get("claim"), fact.get("rule")
    unit = values.get("unit", "g")
    days = _parse_days(fact.get("days"))
    logged = _parse_days(sheet.get("days_included")) or days
    out: dict[str, Any] = {"unit": unit, "days_logged": str(len(logged))}
    targets: list[str] = []

    if rule in _DAILY_RULES and claim == "exceeds":
        over = int(values.get("days_exceeding") or len(days))
        out |= {"days_over": str(over), "when": group_days(days, logged),
                "highest_day": values.get("recorded_lower")}
        # One concrete aim: halve the number of days over (5 -> 2, 7 -> 3, 1 -> 0).
        out["target_days"] = str(over // 2)
        targets.append(out["target_days"])
        if fact.get("card_id") and values.get("threshold"):
            out["daily_limit"] = values["threshold"]  # only quotable with a guideline card
    elif rule in _DAILY_RULES and claim == "within":
        out |= {"when": group_days(days, logged), "highest_day": values.get("recorded_upper")}
    elif rule in _AVERAGE_RULES and claim in ("above", "below", "around"):
        lower, upper = _dec(values.get("recorded_lower")), _dec(values.get("recorded_upper"))
        target = _dec(values.get("target"))
        out["days_counted"] = str(len(days))
        if target is not None:
            out["target"] = _s(target)
        # A real log leaves tiny gaps: bounds 2% apart are one number to a reader. The one nearer
        # the target is given, so the distance to it is never overstated.
        if lower is not None and upper is not None and upper - lower <= upper * _SAME:
            out["average"] = _s(upper if claim == "below" else lower)
        elif claim == "above" and lower is not None:
            out["average_at_least"] = _s(lower)
        elif claim == "below" and upper is not None:
            out["average_at_most"] = _s(upper)
        if target is not None and claim in ("above", "below"):
            near = lower if claim == "above" else upper
            if near is not None:
                out["gap_per_day"] = _s(abs(near - target).quantize(Decimal(1)))
                targets += [out["gap_per_day"], out["target"]]

    contributors = {c.get("id"): c for c in fact.get("contributors") or []}
    if contributors:
        out["contributors"] = [
            {"name": c.get("name"), "share_pct": _share_pct(c.get("share"))}
            for c in contributors.values()
        ]
    swaps = []
    for sw in fact.get("swaps") or []:
        saving = _swap_saving(sw, contributors)
        swaps.append({"id": sw.get("id"), "name": sw.get("name"), "saving_per_week": saving})
        if saving:
            targets.append(saving)
    if swaps:
        out["swaps"] = swaps
    out["targets"] = targets
    return out


def stat_numbers(stats: dict[str, Any]) -> set[str]:
    """Every number a fact's stats make quotable."""
    out: set[str] = set()
    for key, v in stats.items():
        if key in ("unit", "targets", "when", "contributors", "swaps"):
            continue
        if isinstance(v, str) and (d := _dec(v)) is not None:
            out.add(_s(d))
    for c in stats.get("contributors") or []:
        if c.get("share_pct"):
            out.add(c["share_pct"])
    for sw in stats.get("swaps") or []:
        if sw.get("saving_per_week"):
            out.add(sw["saving_per_week"])
    return out


def with_stats(view: dict[str, Any]) -> dict[str, Any]:
    """A copy of the LLM view whose facts carry their ``stats``, without the ``message`` written
    for the screen: it holds ranges and dates the advice may not repeat."""
    return {**view, "facts": [{**{k: v for k, v in f.items() if k != "message"},
                               "stats": fact_stats(f, view)}
                              for f in view.get("facts") or []]}
