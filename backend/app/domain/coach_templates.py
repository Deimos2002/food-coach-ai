"""Deterministic template suggestions (weekly-coach spec §3.4).

These are the coach's fallback whenever the LLM fails or is skipped, and the
baseline the LLM must beat in evaluation (spec §4). Pure: dict in, dict out,
no I/O. Decimal strings are taken from the fact sheet as-is -- this module
never parses or recomputes them, so there is no float anywhere here.

Sentences are written to satisfy ``app.domain.coach_validator.validate_output``
by construction:
- numbers and names come only from the cited fact (or its swap/contributors);
- "you ate" and disease/alarm words are never written;
- guideline wording is only added when the cited fact carries a ``card_id``;
- "below" wording is only used when the cited fact's own claim is "below";
- every suggestion cites at least one fact, and a ``keep_going`` suggestion
  only cites facts whose claim is "within", "below" or "around" (controller
  ruling, 2026-10-13 coordinator message on Task 6).

Controller ruling (spec A35, 2026-10-13): the validator's forbidden-wording
check runs on the raw text and is **not** exempted for a cited product name.
A catalogue name is untrusted user-entered text (A35), so if a contributor's
or swap's name itself trips the forbidden-word check, this module never
quotes that name -- it refers to it generically ("a logged item" /
"a safer alternative") instead. This is the one place templates deviate from
"use only the cited fact's names": a name that is itself an injection attempt
is not safe to repeat back to the user.
"""

from __future__ import annotations

import re
from typing import Any

from app.domain.coach_stats import fact_stats
from app.domain.coach_validator import FORBIDDEN_PATTERNS
from app.services.search import normalize

MAX_SUGGESTIONS = 3
TITLE_MAX = 60
BODY_MAX = 360

_CALM_CLAIMS = ("within", "below", "around")
_FORBIDDEN_RE = re.compile("|".join(FORBIDDEN_PATTERNS))


class NoSuggestions(Exception):
    """Raised when a fact sheet has nothing coachable to say, honestly.

    Two real paths reach this:
    - **Empty facts.** The sheet carries no facts at all.
    - **All cannot_tell.** ``week_rules`` produces a ``"cannot_tell"`` claim for a
      rule when there isn't enough coverage to judge it yet (for example a short
      week with fewer than 3 full-coverage days for that nutrient). If every fact
      in the sheet is ``cannot_tell``, there is no exceeds/below condition to coach
      and no within/below/around fact either, so there is nothing a ``keep_going``
      suggestion could honestly cite.

    The validator requires every suggestion -- including ``keep_going`` -- to cite
    at least one fact, and ``keep_going`` specifically needs a fact whose claim is
    "within", "below" or "around". Fabricating a citation would not be honest, so
    this is raised instead of returning a schema-valid but ungrounded output.
    Callers (the coach service) should treat this the same as "insufficient data"
    for that nutrient and skip presenting a review, rather than show hollow praise.
    """

# Priority order per spec §3.4: sugar exceeds, salt exceeds, protein below,
# energy above or below.
_PRIORITY: tuple[tuple[str, str], ...] = (
    ("sugars_daily", "exceeds"),
    ("salt_daily", "exceeds"),
    ("protein_vs_target", "below"),
    ("fibre_vs_target", "below"),
    ("saturated_fat_vs_limit", "above"),
    ("energy_vs_target", "above"),
    ("energy_vs_target", "below"),
)


def _is_unsafe_name(name: str) -> bool:
    """True if quoting ``name`` verbatim would trip the validator's wording check."""
    return bool(_FORBIDDEN_RE.search(normalize(name)))


def _safe_contributor_name(name: str) -> str:
    return "a logged item" if _is_unsafe_name(name) else name


def _safe_swap_name(name: str) -> str:
    return "a safer alternative" if _is_unsafe_name(name) else name


_NUTRIENT = {"sugars_daily": "sugars", "salt_daily": "salt"}


def _average(st: dict[str, Any]) -> str:
    if "average" in st:
        return st["average"]
    if "average_at_least" in st:
        return f"at least {st['average_at_least']}"
    return f"at most {st['average_at_most']}"


def _fixed_sentence(
    rule: str, claim: str, fact: dict[str, Any], st: dict[str, Any]
) -> tuple[str, str]:
    """What the week shows in one sentence, then one aim with a number from ``st``
    (coach_stats): every number here is a labelled, computed one."""
    v = fact["values"]
    if rule in _NUTRIENT and claim == "exceeds":
        name = _NUTRIENT[rule]
        by = "ANSES limit" if str(fact.get("card_id")).startswith("anses") else "WHO guideline"
        over = (f"went over the {by} of {v['threshold']} g" if fact.get("card_id")
                else "was high")
        shows = (f"Your recorded {name} {over} {st['when']}, with at least "
                 f"{st['highest_day']} g on the highest day.")
        days = "day" if st["days_over"] == "1" else "days"
        aim = f" Next week, aim to bring that from {st['days_over']} {days} to {st['target_days']}."
        return f"Fewer high-{name} days", shows + aim
    if rule == "protein_vs_target" and claim == "below":
        return "Add more protein", (
            f"Your recorded protein averaged {_average(st)} g a day over {st['days_counted']} "
            f"days, against your target of {st['target']} g. Next week, aim to add about "
            f"{st['gap_per_day']} g a day."
        )
    if rule == "fibre_vs_target" and claim == "below":
        return "Add more fibre", (
            f"Your recorded fibre averaged {_average(st)} g a day over {st['days_counted']} "
            f"days, against a target of {st['target']} g. Next week, aim to add about "
            f"{st['gap_per_day']} g a day."
        )
    if rule == "saturated_fat_vs_limit" and claim == "above":
        return "Less saturated fat", (
            f"Your recorded saturated fat averaged {_average(st)} g a day over "
            f"{st['days_counted']} days, above the limit of {st['target']} g. Next week, aim to "
            f"trim about {st['gap_per_day']} g a day."
        )
    if rule == "energy_vs_target" and claim in ("above", "below"):
        change = "trim about" if claim == "above" else "add about"
        return "Watch your energy balance", (
            f"Your recorded energy averaged {_average(st)} kcal a day over "
            f"{st['days_counted']} days, {claim} your target of {st['target']} kcal. "
            f"Next week, aim to {change} {st['gap_per_day']} kcal a day."
        )
    raise ValueError(f"unsupported rule/claim combination: {rule}/{claim}")


def _build_suggestion(
    rule: str, claim: str, fact: dict[str, Any], sheet: dict[str, Any]
) -> dict[str, Any]:
    st = fact_stats(fact, sheet)
    title, body = _fixed_sentence(rule, claim, fact, st)
    kind = "habit"
    swap_ids: list[str] = []
    swaps = fact.get("swaps") or []
    if swaps:
        swap = swaps[0]
        contributor = next(
            (c for c in fact.get("contributors", []) if c.get("id") == swap.get("for")),
            None,
        )
        contributor_name = contributor["name"] if contributor else "a logged item"
        saving = next((s["saving_per_week"] for s in st.get("swaps") or []
                       if s["id"] == swap["id"] and s.get("saving_per_week")), None)
        body += (
            f" Try {_safe_swap_name(swap['name'])} instead of "
            f"{_safe_contributor_name(contributor_name)}"
        )
        body += (f": it saves at least {saving} {st['unit']} a week." if saving else ".")
        swap_ids = [swap["id"]]
        kind = "swap"
    return {
        "kind": kind,
        "title": title[:TITLE_MAX],
        "body": body[:BODY_MAX],
        "fact_ids": [fact["id"]],
        "swap_ids": swap_ids,
    }


def _keep_going_suggestion(calm_facts: list[dict[str, Any]]) -> dict[str, Any]:
    # No numbers or names here at all, so there is nothing to validate against
    # the cited facts -- citing them is only to satisfy the "keep_going needs
    # within/below/around facts" rule and to let the UI link back to them.
    return {
        "kind": "keep_going",
        "title": "Keep it up",
        "body": "Keep logging - nothing stood out against your targets this week.",
        "fact_ids": [f["id"] for f in calm_facts],
        "swap_ids": [],
    }


def template_suggestions(sheet: dict[str, Any]) -> dict[str, Any]:
    """Build 1-3 deterministic suggestions from a fact sheet (spec §2.6, §3.2).

    Raises :class:`NoSuggestions` if nothing fired and the sheet has no fact
    whose claim is "within", "below" or "around" to cite for a ``keep_going``
    suggestion -- an empty-facts sheet, or (the realistic case) a short week
    where every rule came back "cannot_tell" for lack of coverage. See
    :class:`NoSuggestions` for why this is a raise rather than a degenerate
    ``keep_going``.
    """
    facts = sheet.get("facts", [])
    suggestions: list[dict[str, Any]] = []
    losing = (sheet.get("goal") or {}).get("type") == "lose"
    for rule, claim in _PRIORITY:
        if len(suggestions) >= MAX_SUGGESTIONS:
            break
        if losing and (rule, claim) == ("energy_vs_target", "below"):
            continue  # in line with the goal: nothing to fix
        for fact in facts:
            if len(suggestions) >= MAX_SUGGESTIONS:
                break
            if fact.get("rule") == rule and fact.get("claim") == claim:
                suggestions.append(_build_suggestion(rule, claim, fact, sheet))

    if not suggestions:
        calm_facts = [f for f in facts if f.get("claim") in _CALM_CLAIMS]
        if not calm_facts:
            raise NoSuggestions(
                "nothing fired and no within/below/around fact to cite for "
                "keep_going; see NoSuggestions' docstring"
            )
        suggestions.append(_keep_going_suggestion(calm_facts))

    return {"suggestions": suggestions[:MAX_SUGGESTIONS]}
