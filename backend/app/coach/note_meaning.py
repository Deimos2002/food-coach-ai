"""Does the note say what the brief means, and not only use its words and numbers?

``note.check_note`` makes sure that every number and food comes from the brief. That lets through
"Pour juice in place of water" and "400 g a day, above the 490 g of the French advice". The
checks here read the roles: what replaces what, at which meal, more or less, and which number is
the client's and which the reference. They prefer to refuse: ``plain`` then says the same things
in the app's own words, taken from the brief.

Pure. Texts are lowercase ``canon`` text with number words written as digits.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

_MEALS = {
    "breakfast": re.compile(r"\bbreakfasts?\b|\bmornings?\b"),
    "lunch": re.compile(r"\blunch(?:es)?\b|\bmidday\b|\bnoon\b"),
    "dinner": re.compile(r"\bdinners?\b|\bevenings?\b|\bsupper\b"),
    "snack": re.compile(r"\bsnacks?\b|\bafternoons?\b"),
}
_SMALL = frozenset(
    ["the", "and", "with", "for", "your", "some", "any", "one", "this", "that", "usual", "amount", "more", "place", "still", "or", "of"])
_IN_PLACE = re.compile(
    r"(?:in (?:the )?place of|instead of|rather than|\breplac(?:e|es|ed|ing)|\bswap(?:s|ped|ping)?"
    r"|\btrad(?:e|es|ing)|\bexchang(?:e|es|ing)|\bswitch(?:es|ing)? from) "
    r"((?:[a-z'-]+ ?){1,6})")
_BY = re.compile(
    r"\b(?:replac(?:e|es|ed|ing)|swap(?:s|ped|ping)?|trad(?:e|es|ing)|exchang(?:e|es|ing)"
    r"|switch(?:es|ing)?)\b[^.;!?]*? (?:with|for|by|to) ((?:[a-z'-]+ ?){1,6})")
_STOP_AT = re.compile(r"\b(?:with|for|by|to|at|on|in|when|and keep|every)\b")
_CLAUSES = re.compile(r"[.;!?]|\b(?:while|but)\b|,? and (?=keep|leave)|, (?=the (?:one|other)|keep|leave)")
_KEEPS = re.compile(r"\b(?:keep|stays?|leave)\b")
_LESS = re.compile(r"\b(?:less|fewer|cut|reduce|remove|skip|leave out|without|half|halve)\b")
_MORE = re.compile(r"\b(?:more|double|extra|add)\b")
_REMOVES = re.compile(
    r"\b(?:less|fewer|no|without|skip|leave|half|away|instead|in place|replac\w+|swap|cut|keep|stays?)\b")
_NOT = re.compile(r"\b(?:do not|don't|never|avoid|stop|not)\b")
_AMOUNT = re.compile(
    r"(\d+(?:\.\d+)?) ?(kg|mg|g|ml|cl|litres?|liters?|l|kcal|calories|%)?(?![a-z])(?: (?:a|per) (day|week|month|meal))?")
_COMPARED = re.compile(r"(?:above|over|beyond|past|than|against|versus|instead of|advice (?:of|is)) (?:the )?(\d+)")
_WAS = re.compile(r"(?:against|from|than|versus|instead of|after|compared (?:with|to)) (?:the )?(\d+)")


def _stem(word: str) -> str:
    return re.sub(r"(?:ies|ie|y|es|s|e)$", "", word)


def _words(text: str) -> set[str]:
    return {_stem(w) for w in re.findall(r"[a-z]{3,}", text) if w not in _SMALL}


def _meals(text: str) -> set[str]:
    return {m for m, pattern in _MEALS.items() if pattern.search(text)}


def _swap(step: str) -> tuple[set[str], set[str]] | None:
    """The words that tell the new food from the old one, for a step "X in place of the Y"."""
    m = re.search(r"^(.*?),? in place of (?:the )?([^,;]+)", step)
    if m is None:
        return None
    when = _words("every each day days time times breakfasts mornings lunch lunches dinners"
                  " evenings snacks afternoons")
    new, old = _words(m.group(1)) - when, _words(m.group(2)) - when
    return new - old, old - new or old


def _replaced(text: str, new: set[str], old: set[str]) -> bool | None:
    """True when the text puts the new food in the place of the old one, False when it says the
    reverse, None when it speaks of no replacement."""
    found = None
    for pattern, right, wrong in ((_IN_PLACE, old, new), (_BY, new, old)):
        for m in pattern.finditer(text):
            named = _words(_STOP_AT.split(m.group(1))[0])
            if named & wrong and not named & right:
                return False
            found = found or bool(named & right) or None
    return found


def step_errors(said: Mapping[str, str], part: Mapping[str, str]) -> list[str]:
    """``said``: title, do and perhaps when. ``part``: that part of the brief."""
    step, do, title, when = part["step"].lower(), said["do"], said["title"], said.get("when", "")
    out = []
    if refused := sorted({m.group(0) for t in said.values() for m in _NOT.finditer(t)} - set(_NOT.findall(step))):
        out.append(f"say what to do, not what to avoid: leave out {', '.join(refused)}")

    main_meals = _meals(step.partition(";")[0])
    allowed = _meals(" ".join(part.get(k, "").lower() for k in ("step", "moment", "already_logged")))
    if other := sorted(_meals(" ".join(said.values())) - allowed):
        out.append(f"the step is not about {', '.join(other)}")
    if main_meals and not main_meals & _meals(f"{title} {do}"):
        out.append(f"name the meal of the step: {', '.join(sorted(main_meals))}")
    if "every" in step and not re.search(r"\b(?:every|each|all|daily)\b", f"{title} {do}"):
        out.append("the step is for every time: say so")
    if re.search(r"\bevery other\b|\b(?:every|each) (?!time)", f"{title} {do}") and "every" not in step:
        out.append(f"the step is not for every time: {part['step']}")

    swap = _swap(step)
    if swap:
        new, old = swap
        if any(_replaced(t, new, old) is False for t in said.values()):
            out.append(f"it is the other way round: {part['step']}")
        elif not _replaced(do, new, old):
            out.append(f"say what takes the place of what: {part['step']}")
        for clause in _CLAUSES.split(do):
            if _replaced(clause, new, old):
                if main_meals and not _meals(clause) <= main_meals:
                    out.append(f"the change is at {', '.join(sorted(main_meals))} only")
            elif _KEEPS.search(clause) and _words(clause) & old and _meals(clause) & main_meals:
                out.append(f"the change is at {', '.join(sorted(main_meals))}: it does not stay there")
        for name, text in (("title", title), ("when", when)):
            words = _words(text)
            if words & old and not words & new and not _REMOVES.search(text):
                out.append(f"{name}: the step is about what takes its place")
    elif step.startswith("half "):
        if not re.search(r"\bhal(?:f|ve)\b", do) or _MORE.search(do):
            out.append(f"the step is to have half: {part['step']}")
    elif found := _LESS.search(do):
        out.append(f"the step adds a food: leave out {found.group(0)}")
    return out


def amount_errors(text: str, given: str) -> list[str]:
    """A number keeps its unit and its period: 490 g a day is not 490 kg, nor 490 g a week."""
    known: dict[str, set[tuple[str, str]]] = {}
    for n, unit, period in _AMOUNT.findall(given):
        known.setdefault(n, set()).add((unit[:5], period))
    out = []
    for n, unit, period in _AMOUNT.findall(text):
        if n not in known:
            continue  # reported as a number that is not in the brief
        if unit and unit[:5] not in {u for u, _ in known[n]}:
            out.append(f"{n} {unit} is not in the JSON with that unit")
        elif period and (periods := {p for u, p in known[n] if p and u == unit[:5]}) and period not in periods:
            out.append(f"{n} {unit} is for a {', '.join(sorted(periods))}, not a {period}")
    return out


def _first(text: str | None) -> str | None:
    m = re.search(r"\d+(?:\.\d+)?", text or "")
    return m.group(0) if m else None


def keep_errors(keep: str, win: Mapping[str, str]) -> list[str]:
    """The praise gives the client's figure as theirs, and the reference as the reference."""
    out = []
    if trend := win.get("trend"):
        steps = re.findall(r"\d+(?:\.\d+)?(?= g)", trend)
        told = [n for n in re.findall(r"\d+(?:\.\d+)?(?= g)", keep) if n in steps]
        if told != steps[len(steps) - len(told):] or not told:
            out.append(f"keep: give the figures in their order: {trend}")
        if re.search(r"\b(?:down|fell|fall\w*|drop\w*|less|lower)\b", keep):
            out.append("keep: it went up")
        return out
    now, reference, before = _first(win.get("this_week")), _first(win.get("french_advice")), _first(win.get("last_week"))
    compared = win.get("compared", "")
    if now is None:
        return out
    if win["this_week"].startswith("under"):
        return ["keep: it is under the limit"] if re.search(r"(?<!not )\b(?:above|over|exceed\w*|more than|reach\w*)\b", keep) else []
    was = {m.group(1) for m in _WAS.finditer(keep)}
    figures = [n for n in re.findall(r"\d+(?:\.\d+)?", keep) if not (n == before and n in was)]
    if not figures or figures[0] != now:
        out.append(f"keep: this week's figure is {win['this_week']}, say it first")
    if wrong := {m.group(1) for m in _COMPARED.finditer(keep)} - {x for x in (reference, before) if x}:
        out.append(f"keep: {', '.join(sorted(wrong))} is not the reference, {win.get('french_advice', '')} is")
    if (start := re.search(r"\bfrom (\d+)", keep)) and start.group(1) != before:
        out.append(f"keep: last week was {win.get('last_week', 'not given')}")
    if compared.startswith("what") and re.search(r"\b(?:above|over|more than|beyond|exceed\w*)\b", keep):
        out.append("keep: it is what the French advice asks, not above it")
    if compared.startswith("above") and re.search(r"\b(?:less than|short of|lower|not)\b", keep):
        out.append("keep: it is above the French advice")
    return out


def opening_errors(opening: str, sent: Mapping[str, Any]) -> list[str]:
    """The meals are those of the log, and the two weeks are not swapped."""
    last = sent.get("last_step")
    seen = " ".join([*(sent[p]["this_week"] for p in ("main", "second") if p in sent),
                     *([last["step"], last["numbers"]] if last else [])]).lower()
    out = []
    if _meals(seen) and (other := sorted(_meals(opening) - _meals(seen))):
        out.append(f"the log says nothing about {', '.join(other)} here")
    if last and last["result"] != "not in the log yet":
        now, was = re.findall(r"\d+(?:\.\d+)?", last["numbers"])[:2]
        if wrong := {m.group(1) for m in _WAS.finditer(opening)} - {was}:
            out.append(f"it was {was} the week before and is {now} now, not {', '.join(sorted(wrong))}")
        figures = re.findall(r"\d+(?:\.\d+)?", opening)
        if now != was and figures[:1] == [was] and not _WAS.search(opening):
            out.append(f"it was {was} the week before and is {now} now")
    return out


def _sentence(text: str) -> str:
    return f"{text[:1].upper()}{text[1:]}".rstrip(".") + "."


def plain(note: Mapping[str, Any], sent: Mapping[str, Any]) -> dict[str, Any]:
    """The note with every sentence that carries a fact written by the app from the brief. The
    model keeps the titles and the moment."""
    out: dict[str, Any] = {**note}
    for part in ("main", "second"):
        if part in sent:
            out[part] = {**note[part], "do": _sentence(sent[part]["step"])}
    if win := sent.get("win"):
        figure = win.get("trend") or win["this_week"]
        advice = f". The French advice is {win['french_advice']}" if "french_advice" in win else ""
        out["keep"] = _sentence(f"{win['about']}: {figure}{advice}")
    if last := sent.get("last_step"):
        if last["result"] == "not in the log yet":
            tail = " Here is a smaller step." if "smaller" in last["now"] else ""
            out["opening"] = _sentence(f"{last['step']}: not in the log yet") + tail
        else:
            out["opening"] = _sentence(f"{last['step']}: {last['numbers']}")
    elif "main" in sent:
        out["opening"] = _sentence(f"{sent['main']['about']}: {sent['main']['this_week']}")
    return out
