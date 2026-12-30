"""The weekly note: what the model is asked to word, and what its answer must pass.

``app.domain.coach_brief`` has already chosen the change, the second idea and the thing to
keep. The model gets only those facts, writes a few sentences around them, and ``check_note``
refuses every number, food, product or claim that is not in them. The sentences that compare
the log with a target (``why``) are the app's own and are added afterwards.

The instructions are assembled for the case at hand: a small model follows five lines that all
apply better than fifty of which most do not. The brief is about 300 tokens, the whole
question about 1,000.

Pure, except ``read_brief``, which reads the log.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from datetime import timedelta
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from app.coach import note_meaning
from app.coach.factsheet import complete_set, guide_items, load_items
from app.config import BACKEND_DIR
from app.domain.coach_brief import WeekLog, choose
from app.domain.coach_validator import FORBIDDEN, ValidationError, canon, strip_names, uncited_names
from app.domain.food_guide import SOURCE_URL, evaluate_guide
from app.domain.food_rules import AVOID, OK, Food, Rules, check
from app.domain.plate import short_name
from app.domain.week_rules import iso_week_days, iso_week_of
from app.services import food_rules
from app.services.logging import meal
from app.services.search import normalize

PROMPT_VERSION = "v10"
PROMPT_PATH = BACKEND_DIR / "prompts" / "coach" / f"{PROMPT_VERSION}.md"
MAX_TOKENS = 450
_DECLINED_WEEKS = 8  # "Not for me" keeps a subject away for two months
_MAX_OPENING, _MAX_TITLE, _MAX_TEXT = 170, 48, 330

# --- the brief -------------------------------------------------------------------------------


def _week_logs(conn: Connection, iso_week: str, facts: list[dict[str, Any]]) -> list[WeekLog]:
    """The two weeks before and this one. Only this week needs its fact sheet for the advice;
    the earlier ones are compared on foods and averages."""
    monday = iso_week_days(iso_week)[0]
    days = [monday + timedelta(days=d) for d in range(-14, 7)]
    items = load_items(conn, days)
    moments = dict(conn.execute(
        sa.select(meal.c.id, meal.c.meal_type).where(meal.c.day.between(days[0], days[-1]))
    ).all())
    complete = complete_set(conn, days[0], days[-1])
    logs = []
    for start in (0, 7, 14):
        week = tuple(days[start:start + 7])
        mine = [{**i, "meal_type": moments[i["meal_id"]]} for i in items if i["day"] in week]
        done = frozenset(complete & set(week))
        logs.append(WeekLog(
            days=week, complete=done, items=mine,
            guide={x.key: x for x in evaluate_guide(guide_items(mine), set(done))},
            facts={f["rule"]: f for f in facts} if start == 14 else {},
        ))
    return logs


def _earlier(
    conn: Connection, iso_week: str, rules: Rules, goal: str | None
) -> tuple[dict | None, str | None, set[str]]:
    """The step the client said they would try last week, last week's praise, and the subjects
    answered "Not for me" lately. A step from before a new rule or goal is not followed up."""
    monday = iso_week_days(iso_week)[0]
    weeks = [iso_week_of(monday - timedelta(weeks=n)) for n in range(_DECLINED_WEEKS)]
    reviews = conn.execute(sa.text(
        "SELECT id, iso_week, suggestions, fact_sheet FROM coach_review WHERE iso_week = ANY(:w) ORDER BY id DESC"
    ), {"w": weeks}).all()
    answers = {(r.review_id, r.suggestion_index): r.value for r in conn.execute(sa.text(
        "SELECT review_id, suggestion_index, value FROM coach_feedback WHERE review_id = ANY(:r) ORDER BY id"
    ), {"r": [r.id for r in reviews]})}
    # Reviews from before the note have no topic: they are not followed up.
    said = [(r.iso_week == weeks[1] and still_fits(r.fact_sheet, rules, goal), s, answers.get((r.id, i)))
            for r in reviews for i, s in enumerate(r.suggestions) if "topic" in s]
    last = next((s["step"] for week_before, s, answer in said if week_before and answer == "will_try" and "step" in s), None)
    praise = next((s["topic"] for week_before, s, _ in said if week_before and s["kind"] == "keep_going"), None)
    return last, praise, {s["topic"] for _, s, answer in said if answer == "down"}


def read_brief(conn: Connection, iso_week: str, sheet: Mapping[str, Any]) -> dict[str, Any]:
    """``choose`` for a real week, with the names of its foods (``logged``) for the checker."""
    rules, _ = food_rules.load(conn)
    goal = (sheet.get("goal") or {}).get("type")
    last, praise, declined = _earlier(conn, iso_week, rules, goal)
    weeks = _week_logs(conn, iso_week, sheet["facts"])
    brief = choose(
        weeks,
        # Fails closed, like the dish ideas: what may not fit is not proposed.
        allowed=lambda name, group: check(Food(name, group), rules).status == OK,
        goal=goal, last=last, last_win=praise, declined=declined,
    )
    return {**brief, "logged": sorted({i["name"] for i in weeks[-1].items})}


def rules_of(rules: Rules) -> dict[str, Any]:
    """The food rules an answer was written under, kept with it and never sent to the model."""
    return {"halal": rules.halal, "no_pork": rules.no_pork, "no_alcohol": rules.no_alcohol,
            "allergens": sorted(rules.allergens)}


def still_fits(sheet: Mapping[str, Any], rules: Rules, goal: str | None) -> bool:
    """May stored advice still be shown? Not once a rule was added or the goal has changed. Advice
    from before the rules were kept with it counts as written under none."""
    then = {**rules_of(Rules()), **(sheet.get("rules") or {})}
    now = rules_of(rules)
    return (all(then[k] or not now[k] for k in ("halal", "no_pork", "no_alcohol"))
            and set(now["allergens"]) <= set(then["allergens"])
            and (sheet.get("goal") or {}).get("type") == goal)


def view(brief: Mapping[str, Any]) -> dict[str, Any]:
    """What the model is sent, and all of it."""
    names = {"last": "last_step"}
    return {names.get(k, k): brief[k]["for_ai"] for k in ("last", "main", "second", "win") if brief[k]}


# --- the question ----------------------------------------------------------------------------


def _strings(*keys: str) -> dict[str, Any]:
    return {"type": "object", "additionalProperties": False, "required": list(keys),
            "properties": {k: {"type": "string"} for k in keys}}


_PARTS = {"main": ("title", "do", "when"), "second": ("title", "do")}


def schema(sent: Mapping[str, Any]) -> dict[str, Any]:
    out = _strings("opening", *(["keep"] if "win" in sent else []))
    for part, keys in _PARTS.items():
        if part in sent:
            out["required"].append(part)
            out["properties"][part] = _strings(*keys)
    return {"name": "coach_note", "schema": out}


def _case(sent: Mapping[str, Any]) -> str:
    last = sent.get("last_step")
    if last is None:
        return "habit" if "main" in sent else "calm"
    if last["result"] != "not in the log yet":
        return ("done" if last["result"] == "done" else "partly") if "main" in sent else "done, calm"
    return "smaller" if "smaller" in last["now"] else "other" if "main" in sent else "other, calm"


# case: what the opening says, and how it sounds for the client of the example
_OPENING = {
    "habit": ("One full sentence on what `main.this_week` shows, with its number if there is one. Leave the step for later.",
              "There is a pastry with the coffee on 6 of 7 mornings."),
    "calm": ("Say that nothing in this week needs changing.",
             "A calm week: nothing here needs changing."),
    "smaller": ("Say that the change in `last_step` is not in the log yet, without blame, and that this step is smaller.",
                "Bread in place of the croissant has not happened yet: still 6 pastries. So here is a smaller step."),
    "other": ("Say that the change in `last_step` is not in the log yet, without blame, and that this week looks at something else.",
              "Bread in place of the croissant has not happened yet: still 6 pastries. It can wait, so here is something else."),
    "other, calm": ("Say that the change in `last_step` is not in the log yet, without blame, and that nothing else needs changing.",
                    "Bread in place of the croissant has not happened yet: still 6 pastries. Nothing else needs changing."),
    "partly": ("Say that part of the change in `last_step` is in the log, with both `numbers`.",
               "Some mornings have changed: 4 pastries, against 6 the week before."),
    "done": ("Start with the good news: the change in `last_step` is in the log, with both `numbers`.",
             "Bread for breakfast worked: 2 pastries, against 6 the week before."),
    "done, calm": ("Start with the good news: the change in `last_step` is in the log, with both `numbers`. Then say that nothing else needs changing.",
                   "Bread for breakfast worked: 2 pastries, against 6 the week before. Nothing else needs changing."),
}
_EXAMPLE = {
    "main": {"title": "Bread and butter on 3 mornings",
             "do": "On 3 mornings, swap the croissant for a piece of wholemeal bread with butter. The other days stay as they are.",
             "when": "When the coffee is running, cut the bread and put it on the table."},
    "second": {"title": "Lentils once more",
               "do": "Add lentils at 1 more meal. The lentil salad, already on 1 lunch this week, is an easy one to repeat."},
    "keep": "Vegetables are up two weeks in a row: 310 g, then 350 g, now 420 g a day.",
}


def instructions(sent: Mapping[str, Any]) -> str:
    case, example = _OPENING[_case(sent)]
    fields = [f"- opening: at most 140 characters. {case}"]
    answer: dict[str, Any] = {"opening": example}
    if "main" in sent:
        fields.append(
            "- main.title: the change as an action, at most 45 characters. main.do: the step in "
            "`main.step`, complete, in 1 or 2 sentences. main.when: one sentence that starts with "
            '"When", takes the moment in `main.moment` and says the small thing to do then.')
        answer["main"] = _EXAMPLE["main"]
    if "second" in sent:
        extra = " Say also what `already_logged` says." if "already_logged" in sent["second"] else ""
        fields.append(
            "- second.title: at most 45 characters. second.do: the step in `second.step`, complete, "
            f"in 1 or 2 sentences.{extra}")
        answer["second"] = _EXAMPLE["second"]
    if "win" in sent:
        fields.append("- keep: one sentence on `win`, with its numbers.")
        answer["keep"] = _EXAMPLE["keep"]
    return (PROMPT_PATH.read_text(encoding="utf-8").replace("{FIELDS}", "\n".join(fields))
            .replace("{EXAMPLE}", json.dumps(answer, ensure_ascii=False)))


# --- the answer ------------------------------------------------------------------------------

_DIGITS = {w: str(n) for n, w in enumerate(
    ("two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
     "thirteen", "fourteen"), start=2)}
_WORDS = re.compile(rf"\b(?:{'|'.join(_DIGITS)})\b", re.IGNORECASE)
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
# Clumsy: worth a second try, not worth losing the note (``coach.service._call_llm``).
_STYLE = re.compile(
    r"\bconsider|\btry to\b|\bremember|great job|well done|\bimportant|balanced diet|as part of|\bensure"
    r"|\bintake|\bboost|\btweak|one of these", re.IGNORECASE)
_WRONG = re.compile(
    r"\bhalf a dozen|\bonce a|\btwice|\bdouble|\bthird of|\bquarter|_|\breach(?:es|ing)?\b|enough to|\bguarantee|\bhealth(?:y|ier)?\b|\blose weight|\bdoctor|\bdiet\b"
    r"|\b(?:mon|tues|wednes|thurs|fri|satur|sun)days?\b|\bclient", re.IGNORECASE)
_BLAME = re.compile(r"\bfail|\bshould have|\bbad\b|\bguilt|\bdisappoint|\bunfortunately|\blazy", re.IGNORECASE)
_EARLIER = re.compile(r"last week|smaller step|not happened|\bstill \d|week before|previous|\byet\b", re.IGNORECASE)
_CLAIMS = re.compile(
    r"\b(?:fib(?:re|er)|vitamin|mineral|iron|calcium|omega|protein|energy|kcal|calorie|sugar|salt|fat|carb"
    r"|variety|digest\w*|heart|immun\w*|cholesterol|muscle|sleep|mood)s?\b", re.IGNORECASE)
_NOT_YET = re.compile(r"\byet\b|\bstill\b|\bnot (?:in|on|happened|changed|there)|has(?:n't| not)", re.IGNORECASE)
# Everyday foods the model likes to add. Each may be named only when the brief names it.
_FOODS = re.compile(
    r"\b(?:apple|avocado|bacon|banana|bean|beef|beer|berr(?:y|ie)|biscuit|bread|broccoli|butter|cake|carrot"
    r"|cereal|cheese|chicken|chickpea|chocolate|coffee|cola|cream|croissant|cucumber|egg|fish|fromage blanc|ham"
    r"|hazelnut|hummus|jam|juice|lentil|mackerel|milk|nut|oat|olive|orange|pasta|pastr(?:y|ie)|pear|pork|potato"
    r"|quark|quinoa|rice|salad|salmon|sardine|sausage|seed|skyr|soda|soup|spinach|tea|tofu|tomato|tuna"
    r"|turkey|walnut|almond|wine|yogh?urt|vegetable|fruit)(?:e?s)?\b", re.IGNORECASE)


def _stem(word: str) -> str:
    return re.sub(r"(?:ies|ie|y|es|s|e)$", "", word.lower())


def _numbers(text: str) -> set[str]:
    return {n.replace(",", ".") for n in _NUMBER.findall(text)}


def _in_digits(text: str) -> str:
    return _WORDS.sub(lambda m: _DIGITS[m.group(0).lower()], text)


# An ending that only says what for: "... to increase oily fish intake."
_PURPOSE = re.compile(r",? to (?:increase|boost|improve|support|raise|reduce)\b[^.;!?]*(?=[.;!?]|$)")


def _unfounded(text: str, sent: Mapping[str, Any]) -> list[str]:
    known = {_stem(c) for c in _CLAIMS.findall(json.dumps(sent, ensure_ascii=False))}
    return sorted({c.lower() for c in _CLAIMS.findall(text) if _stem(c) not in known})


def parse(text: str, sent: Mapping[str, Any]) -> Any:
    """The answer, with number words written as digits so that they are checked too, and
    without the sentences that add a claim of their own ("This adds variety.")."""
    try:
        answer = json.loads(_in_digits(text))
    except ValueError:
        return None
    for part in _PARTS:
        words = answer.get(part) if isinstance(answer, dict) else None
        if isinstance(words, dict) and isinstance(words.get("do"), str):
            do = _PURPOSE.sub("", words["do"])
            kept = [s for s in re.split(r"(?<=[.!?])\s+", do) if not _unfounded(s, sent)]
            words["do"] = " ".join(kept) or words["do"]
        if isinstance(words, dict):  # the step is for next week; only the log is "this week"
            for key in ("title", "do", "when"):
                if isinstance(words.get(key), str):
                    words[key] = " ".join(s if "already" in s else s.replace(" this week", "")
                                          for s in re.split(r"(?<=[.!?])\s+", words[key]))
    return answer


def _fits(note: Any, sent: Mapping[str, Any]) -> bool:
    def strings(obj: Any, keys: Iterable[str]) -> bool:
        return isinstance(obj, dict) and set(obj) == set(keys) and all(
            isinstance(v, str) and v.strip() for v in obj.values())

    parts = [p for p in _PARTS if p in sent]
    return (isinstance(note, dict)
            and strings({k: v for k, v in note.items() if k not in parts},
                        ["opening", *(["keep"] if "win" in sent else [])])
            and all(strings(note.get(p), _PARTS[p]) for p in parts))


def _step_errors(part: str, note: Mapping[str, str], sent: Mapping[str, Any]) -> list[str]:
    """The step must arrive whole: its numbers, and what it is about."""
    said, step = f"{note['title']} {note['do']}", sent[part]["step"]
    out = []
    if re.search(r"\b(?:one|once|another)\b", said, re.IGNORECASE):
        said += " 1"
    if missing := _numbers(step) - _numbers(said):
        out.append(f"{part}.do must give the whole step, with {', '.join(sorted(missing))}")
    foods = {_stem(f) for f in _FOODS.findall(step)}
    if foods and not foods & {_stem(f) for f in _FOODS.findall(said)}:
        out.append(f"{part}.do must name the food of the step: {step}")
    return out


def check_note(
    note: Any, sent: Mapping[str, Any], *, shops: Iterable[str] = (),
    ordinary: frozenset[str] = frozenset(), rules: Rules | None = None,
    logged: Iterable[str] = (),
) -> list[ValidationError]:
    """Everything wrong with the answer, in words the model can act on. Empty: it may be shown.

    ``shops``: products and brands of the catalogue that the text may be naming. ``logged``:
    the names of the week's foods, which may be talked about even if the client avoids them."""
    if not _fits(note, sent):
        return [ValidationError("schema", "return the JSON object with exactly the asked fields, none empty")]
    out: list[ValidationError] = []

    def bad(code: str, detail: str) -> None:
        out.append(ValidationError(code, detail))

    texts = [note["opening"], *(v for p in _PARTS if p in sent for v in note[p].values()), note.get("keep", "")]
    whole, given = canon("\n".join(texts)), _in_digits(canon(json.dumps(sent, ensure_ascii=False)))
    if extra := _numbers(whole) - _numbers(given):
        bad("number", f"these numbers are not in the JSON: {', '.join(sorted(extra))}")
    if style := sorted({m.group(0) for m in _STYLE.finditer(whole)}):
        bad("style", f"do not write: {', '.join(style)}")
    wording = [m.group(0) for r in (_WRONG, _BLAME) for m in r.finditer(whole)]
    wording += [m.group(0) for m in FORBIDDEN.finditer(normalize(whole))]
    if wording:
        bad("wording", f"do not write: {', '.join(sorted(set(wording)))}")
    known = {_stem(f) for f in _FOODS.findall(given)}
    if foods := sorted({f for f in _FOODS.findall(whole) if _stem(f) not in known}):
        bad("name", f"these foods are not in the JSON: {', '.join(foods)}")
    if claims := _unfounded(whole, sent):
        bad("claim", f"the JSON says nothing about: {', '.join(claims)}")
    words = ordinary | set(re.findall(r"[a-z]{2,}", normalize(given)))
    for name in uncited_names(normalize(whole), shops, words, first_word=False):
        bad("name", f"this shop product is not in the JSON: {name}")
    if rules is not None:
        verdict = check(Food(strip_names(whole, [*logged, *map(short_name, logged)])), rules)
        if verdict.status == AVOID:
            bad("food_rules", f"the client avoids a food it names ({'; '.join(verdict.reasons)}): leave it out")

    if len(note["opening"]) > _MAX_OPENING:
        bad("schema", "opening: at most 140 characters")
    for part in (p for p in _PARTS if p in sent):
        if len(note[part]["title"]) > _MAX_TITLE:
            bad("schema", f"{part}.title: at most 45 characters")
        if any(len(v) > _MAX_TEXT for v in note[part].values()):
            bad("schema", f"{part}: at most 2 short sentences")
        for error in _step_errors(part, note[part], sent):
            bad("step", error)
    if "main" in sent and not note["main"]["when"].lower().startswith("when "):
        bad("schema", 'main.when must start with "When"')
    if "win" in sent and _numbers(json.dumps(sent["win"])) and not _numbers(note["keep"]):
        bad("number", "keep must give the numbers of `win`")
    if re.search(r"\bcloser|\bbelow\b|\bunder\b|\balmost|\bnearly|\bnot enough|\btowards?\b", note.get("keep", ""), re.IGNORECASE) \
            and "compared" in sent["win"]:
        bad("direction", f"keep: it is {sent['win']['compared']}")
    out += _opening_errors(note["opening"], sent)
    out += _last_errors(note["opening"], sent.get("last_step"))
    return out + _meaning_errors(note, sent, given)


def _meaning_errors(note: Any, sent: Mapping[str, Any], given: str) -> list[ValidationError]:
    def low(text: str) -> str:
        return _in_digits(canon(text)).lower()

    out = [ValidationError("direction", f"{part}: {error}") for part in _PARTS if part in sent
           for error in note_meaning.step_errors({k: low(v) for k, v in note[part].items()}, sent[part])]
    whole = low("\n".join([note["opening"], *(v for p in _PARTS if p in sent for v in note[p].values()),
                           note.get("keep", "")]))
    out += [ValidationError("number", e) for e in note_meaning.amount_errors(whole, given.lower())]
    if "win" in sent:
        win = {k: low(v) for k, v in sent["win"].items()}
        out += [ValidationError("direction", e) for e in note_meaning.keep_errors(low(note["keep"]), win)]
    return out + [ValidationError("direction", f"opening: {e}")
                  for e in note_meaning.opening_errors(low(note["opening"]), sent)]


def in_plain_words(note: Any, sent: Mapping[str, Any]) -> Any:
    """For an answer that got a fact wrong twice: the app's own sentences take over."""
    return note_meaning.plain(note, sent) if _fits(note, sent) else note


def _opening_errors(opening: str, sent: Mapping[str, Any]) -> list[ValidationError]:
    """The opening tells what the log shows. The plan is not a fact of the week."""
    seen = [f"{sent[p]['about']} {sent[p]['this_week']}" for p in _PARTS if p in sent]
    last = sent.get("last_step")
    log = _in_digits(" ".join([*seen, *([last["step"], last["numbers"]] if last else [])]))
    out = []
    planned = sorted(_numbers(opening) - _numbers(log)) + sorted(
        {f for f in _FOODS.findall(opening) if _stem(f) not in {_stem(x) for x in _FOODS.findall(log)}})
    if planned:
        out.append(ValidationError("direction", "the opening tells what `this_week` shows, not the step: "
                                   f"leave out {', '.join(planned)}"))
    if "main" in sent and not last and (due := _numbers(_in_digits(sent["main"]["this_week"]))) and not due & _numbers(opening):
        out.append(ValidationError("number", f"the opening must give a number of `main.this_week`: {sent['main']['this_week']}"))
    return out


def _last_errors(opening: str, last: Mapping[str, str] | None) -> list[ValidationError]:
    if last is None:
        return ([ValidationError("direction", "there was no earlier step: do not speak of one")]
                if _EARLIER.search(opening) else [])
    out = []
    if last["result"] == "not in the log yet":
        if not _NOT_YET.search(opening):
            out.append(ValidationError("direction", "the opening must say that the last step is not in the log yet"))
        if "smaller" in last["now"] and "smaller" not in opening.lower():
            out.append(ValidationError("direction", "the opening must say that this step is smaller"))
    else:
        if missing := _numbers(last["numbers"]) - _numbers(opening):
            out.append(ValidationError("number", f"the opening must give both numbers: {', '.join(sorted(missing))} is missing"))
        now, unit = last["numbers"].split(",")[0].split(" ")[:2]
        counted = "(?:drink|juice)" if unit == "drinks" else re.escape(unit.rstrip("s"))
        other = r"(?:times|glass|day|meal|lunch|dinner|breakfast|morning|snack|afternoon)"
        # "Water replaced the juice 7 times" when 7 juices are what is left; "from 7 to 14".
        if (not re.search(rf"\b{counted}", opening, re.IGNORECASE)
                or re.search(rf"\b{re.escape(now)} (?!{counted}){other}|\bfrom {re.escape(now)}\b", opening, re.IGNORECASE)):
            out.append(ValidationError("number", f"the opening must say what the number counts: {now} {unit}"))
        if re.search(r"\byet\b|not (?:in|happened)", opening, re.IGNORECASE):
            out.append(ValidationError("direction", "the last step did happen: say so"))
    return out


# --- what is stored and shown ----------------------------------------------------------------

_GUIDE = {"title": "The French food guide", "url": SOURCE_URL, "locator": "mangerbouger.fr"}


def as_suggestions(note: Mapping[str, Any], brief: Mapping[str, Any], cards: Mapping[str, dict]) -> list[dict]:
    """The note as the review's list: the main change, the second idea, what to keep. ``topic``
    and ``step`` are what next week's note follows up on."""
    out: list[dict[str, Any]] = []
    for part in ("main", "second"):
        if chosen := brief[part]:
            words, source = note[part], chosen["source"]
            out.append({
                "kind": "habit", "title": words["title"].rstrip(" ."), "body": words["do"],
                "when": words.get("when"), "why": chosen["why"], "figure": chosen["figure"],
                "topic": chosen["topic"], "fact_ids": chosen["fact_ids"], "swap_ids": [],
                "sources": [_GUIDE] if source == "guide" else [cards[source]] if source in cards else [],
                "step": {**{k: chosen[k] for k in ("topic", "metric", "expect", "unit", "days", "down")},
                         "text": chosen["seen"]},
            })
    if win := brief["win"]:
        out.append({"kind": "keep_going", "title": "Keep this going", "body": note["keep"],
                    "topic": win["topic"], "fact_ids": [], "swap_ids": [],
                    "sources": [_GUIDE] if win["source"] == "guide" else []})
    out[0]["opening"] = note["opening"]
    return out
