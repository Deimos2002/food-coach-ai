"""What the weekly note is about, decided by rules and never by the model.

``choose`` takes three weeks of log and returns one main change, one second idea, one thing to
keep, and what became of the step the client agreed to last week. For each it writes the facts
the model may put into words (``for_ai``) and the sentence that carries the numbers (``why``),
so that no number and no claim about the log depends on the model.

How the change is chosen: the largest gap first, relative to its own target. A gap under
``_WORTH_IT`` is a near miss and is left alone. A step that did not happen comes back smaller;
at its smallest it makes room for another. Advice answered "Not for me" stays out.

Pure: no I/O. Decimal only.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from typing import Any

from app.domain.food_groups import FoodGroup as G
from app.domain.food_guide import GuideItem, GuideLine, days_brought
from app.domain.plate import short_name
from app.domain.values import Nutrient

D = Decimal
_WORTH_IT = D("0.15")
_MOST = D("1.5")  # a limit tripled is not "more urgent" than a food never eaten, only as urgent
_ENERGY_WEIGHT = D(4)  # 10% off the energy target weighs like 40% off another one
_SMALL_STEP = 4  # days or meals: a new habit starts with some of the week, not all of it
_MIN_DAYS = 5  # complete days needed to say that a food is missing, or to compare two weeks
_REAL_DISH_G = D(100)  # an unknown dish this big may hold the missing food: then nothing is said
_DRINKS = frozenset({G.JUICE, G.SUGARY_DRINK})
_GLASS_ML = D(100)
_PLATE = ("breakfast", "lunch", "dinner")
_BY_HABIT = ("dinner", "lunch", "snack", "breakfast")  # which meal to change when two are level
_DAYS = {"breakfast": "mornings", "lunch": "lunches", "dinner": "dinners", "snack": "afternoons"}
_AT = {"breakfast": "breakfast", "lunch": "lunch", "dinner": "dinner", "snack": "snack time"}
_MOMENT = {
    "breakfast": "when you lay out breakfast", "lunch": "when you sit down to lunch",
    "dinner": "when you set the table for dinner", "snack": "when the afternoon break comes",
}
_SHOPPING = "when you write the shopping list"

Allowed = Callable[[str, G | None], bool]
Option = tuple[str, G, int]  # what to put on the plate, its group, what it brings


@dataclass(frozen=True)
class WeekLog:
    days: tuple[date, ...]
    complete: frozenset[date]
    items: Sequence[Mapping[str, Any]]  # as coach.factsheet.load_items returns them
    guide: Mapping[str, GuideLine]
    facts: Mapping[str, Mapping[str, Any]]  # the fact sheet's facts, by rule


@dataclass(frozen=True)
class _Gap:
    topic: str
    score: Decimal
    full: int  # the step that would close the gap, in days or meals
    make: Callable[[int], dict[str, Any]]


# --- small helpers ---------------------------------------------------------------------------


def _n(d: Decimal, places: str = "1") -> str:
    return format(d.quantize(D(places), ROUND_HALF_UP), "f")


def _up(d: Decimal) -> int:
    return int(d.quantize(D(1), ROUND_CEILING))


def _tens(d: Decimal) -> str:
    return _n(d / 10) + "0"


def _known(item: Mapping[str, Any], nutrient: Nutrient) -> Decimal:
    value = item["nutrients"].get(nutrient)
    return value.range.lower if value is not None and value.known and value.range else D(0)


def _a_day(w: WeekLog, nutrient: Nutrient, meal: str | None = None) -> Decimal:
    if not w.complete:
        return D(0)
    return sum((_known(i, nutrient) for i in w.items
                if i["day"] in w.complete and meal in (None, i["meal_type"])), D(0)) / len(w.complete)


def _food(name: str) -> str:
    """ "Bread, baguette" -> "bread": said in a sentence, not looked up in a table."""
    short = short_name(name)
    return short[:1].lower() + short[1:]


def _serving(item: Mapping[str, Any]) -> str:
    grams = item["amount"].lower
    if item["group"] == G.EGGS:
        eggs = max(1, int((grams / 50).quantize(D(1), ROUND_HALF_UP)))
        return f"{eggs} egg{'s' if eggs > 1 else ''}"
    return f"{_n(grams)} {item['unit']} of {_food(item['name'])}"


def _and(words: Sequence[str], last: str = "and") -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} {last} {words[-1]}"


def _times(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def _drinks(w: WeekLog) -> list[Mapping[str, Any]]:
    return [i for i in w.items if i["group"] in _DRINKS and i["amount"].lower >= _GLASS_ML]


def _marks(w: WeekLog, items: Sequence[Mapping[str, Any]]) -> list[int]:
    on = Counter(i["day"] for i in items)
    return [min(on[d], 1) for d in w.days]


def _guide_marks(w: WeekLog, key: str) -> list[int]:
    items = [GuideItem(i["day"], i["meal_id"], i["name"], i["group"], i["amount"]) for i in w.items]
    return [int(m.amount > 0) for m in days_brought(items, w.days)[key]]


_AT_A_MEAL = ("drinks", "fruit_veg", "protein")


def _meal_of(metric: str) -> str | None:
    name, _, meal = metric.partition(":")
    return meal if name in _AT_A_MEAL and meal else None


def _can_show(metric: str, w: WeekLog) -> int:
    """How many days can show the step. A drink left out of dinner needs a dinner in the log."""
    if metric.startswith("drinks:"):
        return len({i["day"] for i in w.items if i["day"] in w.complete and i["meal_type"] == _meal_of(metric)})
    return len(w.complete)


def measure(metric: str, w: WeekLog) -> Decimal:
    """The number a step is followed up on, at its own meal, over the days logged in full."""
    if meal := _meal_of(metric):
        mine = [i for i in w.items if i["day"] in w.complete and i["meal_type"] == meal]
        if metric.startswith("drinks"):
            return D(sum(i["group"] in _DRINKS and i["amount"].lower >= _GLASS_ML for i in mine))
        if metric.startswith("protein"):
            return _a_day(w, Nutrient.PROTEIN, meal)
        grams = sum((i["amount"].lower for i in mine if i["group"] == G.FRUIT_VEG), D(0))
        return grams / len(w.complete) if w.complete else D(0)
    if metric.startswith("food:"):
        return sum((i["amount"].lower for i in w.items
                    if i["day"] in w.complete and i["name"] == metric[5:]), D(0))
    if metric in w.guide:
        return w.guide[metric].lower
    return _a_day(w, Nutrient(metric))


def step_result(before: Decimal, now: Decimal, expect: Decimal, *, down: bool) -> str:
    change = before - now if down else now - before
    if change >= expect * D("0.75"):
        return "done"
    return "partly" if change >= expect * D("0.25") else "not_yet"


# --- the gaps --------------------------------------------------------------------------------


def _step(
    topic: str, size: int, *, metric: str, expect: Decimal, unit: str, down: bool,
    for_ai: dict[str, Any], why: str, figure: dict | None = None,
    fact: Mapping[str, Any] | None = None, source: str | None = None, food: str | None = None,
    seen: str | None = None,
) -> dict[str, Any]:
    """``seen``: what the log will be able to show of the step. It counts what is left out, not
    what took its place, so next week speaks of "fewer juices", never of the water."""
    return {
        "seen": seen or for_ai["step"],
        "topic": topic, "days": size, "metric": metric, "expect": _n(expect, "0.1"), "unit": unit,
        "down": down, "for_ai": for_ai, "why": why, "figure": figure,
        "fact_ids": [fact["id"]] if fact else [], "source": source, "food": food,
    }


def _sweet_drinks(w: WeekLog) -> _Gap | None:
    line, drinks = w.guide["sugary_drinks"], _drinks(w)
    if line.days_over < 2 or not drinks:  # one day over is not a habit
        return None
    meals = Counter(i["meal_type"] for i in drinks)
    meal = max(_BY_HABIT, key=lambda m: (meals[m], -_BY_HABIT.index(m)))
    at_meal = [i for i in drinks if i["meal_type"] == meal]
    size_ml = line.lower / len(drinks)
    on_days = sum(_marks(w, at_meal))
    full = min(on_days, _up(line.excess / size_ml))
    if full > _SMALL_STEP:
        full = on_days  # "every dinner" is easier to keep than 6 dinners of 7
    groups = {i["group"] for i in drinks}
    noun, many = (("juice", "juices") if groups == {G.JUICE} else ("sweet drink", "sweet drinks")
                  if groups == {G.SUGARY_DRINK} else ("juice or sweet drink", "juices and sweet drinks"))
    counted = _times(len(drinks), noun, many)
    every = [m for m in _PLATE if sum(_marks(w, [i for i in drinks if i["meal_type"] == m]))
             >= max(len(w.complete), _MIN_DAYS)]
    where = (f"all at {_AT[meal]}" if len(meals) == 1 and not every else f"one at {_and([f'every {m}' for m in every])}" if every
             else _and([f"{n} at {_AT[m]}" for m, n in meals.most_common()]))
    sugar = sum((_known(i, Nutrient.SUGARS) for i in at_meal), D(0)) / len(at_meal)
    litres = f"{'about ' if line.approx else ''}{_n(line.lower / 1000, '0.1')} litres"

    def make(size: int) -> dict[str, Any]:
        whole = size >= len(w.complete)
        when = f"at every {_AT[meal]}" if whole else f"on {_times(size, _DAYS[meal][:-1] if meal != 'lunch' else 'lunch', _DAYS[meal])}"
        other = [m for m in meals if m != meal]
        return _step(
            "sugary_drinks", size, metric=f"drinks:{meal}", expect=D(size), unit="drinks", down=True,
            seen=f"fewer {many.replace(' and ', ' or ')} at {_AT[meal]}",
            for_ai={
                "about": noun, "this_week": f"{counted}, {where}",
                "step": f"water, still or sparkling with a slice of lemon, {when} in place of the {noun}"
                        + (f"; the one at {_AT[other[0]]} stays" if len(other) == 1 else ""),
                "moment": _MOMENT[meal],
            },
            why=f"Your log has {counted} this week, {litres} in all. The French "
                "advice is one 200 ml glass a day at most, fruit juice included."
                + (f" This step leaves out about {_tens(sugar * size)} g of sugar." if sugar >= 5 else ""),
            figure={
                "kind": "drink", "family": "limit", "what": noun, "instead": "water",
                "rows": [{"label": m.capitalize(), "days": _marks(w, [i for i in drinks if i["meal_type"] == m])}
                         for m in ("breakfast", "lunch", "snack", "dinner") if meals[m]],
                "next": {"label": f"{meal.capitalize()}, next week", "row": meal.capitalize(), "days": size},
            },
            source="guide",
        )

    return _Gap("sugary_drinks", min(line.excess / line.target, _MOST), full, make)


_LESS_MEAT: dict[str, tuple[str, tuple[Option, ...]]] = {
    "processed_meat": ("processed meat", (
        ("eggs", G.EGGS, 0), ("tuna", G.FISH, 0), ("chicken", G.POULTRY, 0), ("lentils", G.PULSES, 0))),
    "red_meat": ("red meat", (
        ("lentils", G.PULSES, 0), ("fish", G.FISH, 0), ("chicken", G.POULTRY, 0))),
}


def _less_meat(topic: str, w: WeekLog, allowed: Allowed) -> _Gap | None:
    line = w.guide[topic]
    about, options = _LESS_MEAT[topic]
    fits = [name for name, group, _ in options if allowed(name, group)]
    mine = [i for i in w.items if i["group"] == topic]
    if line.status != "over" or not fits:
        return None
    meals = len({i["meal_id"] for i in mine})
    each = line.lower / meals
    top = Counter()
    for i in mine:
        top[i["name"]] += int(i["amount"].lower)
    food = _food(top.most_common(1)[0][0])

    def make(size: int) -> dict[str, Any]:
        return _step(
            topic, size, metric=topic, expect=each * size, unit="g", down=True, seen=f"less {about}",
            for_ai={"about": about, "this_week": f"at {_times(meals, 'meal', 'meals')}, mostly {food}",
                    "step": f"{_and(fits[:2], 'or')} in place of the {food}, at {_times(size, 'meal', 'meals')}",
                    "moment": _SHOPPING},
            why=f"Your log has {_n(line.lower)} g of {about} this week. The French advice is "
                f"{_n(line.target)} g at most.",
            figure={"kind": "food", "family": "limit", "what": food, "instead": fits[0],
                    "rows": [{"label": "This week", "days": _marks(w, mine)}]},
            source="guide", food=food,
        )

    return _Gap(topic, min(line.lower / line.target - 1, _MOST),
                min(meals, _SMALL_STEP, _up((line.lower - line.target) / each)), make)


# topic: how it is called, the unit of a step, and what can bring it
_MORE_OF: dict[str, tuple[str, tuple[Option, ...]]] = {
    "pulses": ("lentils, chickpeas and beans", (
        ("lentils", G.PULSES, 0), ("chickpeas", G.PULSES, 0), ("white beans", G.PULSES, 0))),
    "fish": ("fish", (("salmon", G.OILY_FISH, 0), ("sardines", G.OILY_FISH, 0), ("mackerel", G.OILY_FISH, 0))),
    "wholegrain": ("wholegrain bread, pasta or rice", (
        ("wholemeal bread", G.WHOLEGRAIN, 0), ("wholegrain pasta", G.WHOLEGRAIN, 0), ("brown rice", G.WHOLEGRAIN, 0))),
    "nuts": ("unsalted nuts", (("walnuts", G.NUTS, 0), ("almonds", G.NUTS, 0), ("hazelnuts", G.NUTS, 0))),
}


def _unknown_places(w: WeekLog, unit: str) -> set:
    """Meals (or days) with a dish whose foods are not known: the missing food may be in it."""
    key = "meal_id" if unit == "times" else "day"
    return {i[key] for i in w.items if i["group"] in (None, G.DISH) and i["amount"].lower >= _REAL_DISH_G}


def _more_of(topic: str, w: WeekLog, allowed: Allowed) -> _Gap | None:
    line = w.guide[topic]
    about, options = _MORE_OF[topic]
    fits = [name for name, group, _ in options if allowed(name, group)]
    logged = len(w.complete)
    if logged < _MIN_DAYS or not fits:
        return None
    oily_missing = topic == "fish" and w.guide["oily_fish"].lower < 1
    if line.lower + len(_unknown_places(w, line.unit)) >= line.target and not oily_missing:
        return None
    target = line.target * logged / 7
    score = max(1 - line.lower / target, D("0.5") if oily_missing else D(0))
    unit = "meal" if line.unit == "times" else "day"
    have = int(line.lower)
    in_all = "" if logged == 7 else f" in the {logged} days logged in full"
    starch = Counter(_food(i["name"]) for i in w.items if i["group"] == G.STARCH).most_common(1)
    eaten = _guide_marks(w, topic)

    def make(size: int) -> dict[str, Any]:
        some = _and(fits, "or")
        step = {
            "pulses": f"{some} at {_times(size, 'more meal', 'more meals')}",
            "fish": f"{some}, tinned is fine, at {_times(size, 'more meal', 'more meals')}",
            "wholegrain": (f"{some} on {_times(size, 'more day', 'more days')}"
                           + (f", in place of the {starch[0][0]}" if starch else "")),
            "nuts": f"a small handful of {some} on {_times(size, 'more day', 'more days')}",
        }[topic]
        advice = {"pulses": "2 meals a week", "fish": "2 meals a week, one of them an oily fish",
                  "wholegrain": "some every day", "nuts": "a small handful every day"}[topic]
        shown = f"{_times(have, unit, f'{unit}s') if have else f'no {unit}'} with {about}"
        return _step(
            topic, size, metric="oily_fish" if oily_missing and line.lower >= line.target else topic,
            expect=D(size), unit=f"{unit}s", down=False,
            for_ai={"about": about, "this_week": f"{shown}{in_all}"
                    + (", none of them an oily fish" if oily_missing and have else ""),
                    "step": step, "moment": _MOMENT["snack"] if topic == "nuts" else _SHOPPING},
            why=f"Your log has {shown}{in_all}"
                + (", and none is an oily fish" if oily_missing and have else "")
                + f". The French advice is {advice}.",
            figure={"kind": "food", "family": "fish" if topic == "fish" else "seed", "what": about,
                    "rows": [{"label": "This week", "days": eaten}],
                    "next": {"label": "Next week", "days": min(7, sum(eaten) + size)}},
            source="guide",
        )

    missing = 1 if oily_missing else _up(target - line.lower)
    return _Gap(topic, score, min(missing, 1 if unit == "meal" else 3), make)


def _fruit_veg(w: WeekLog, allowed: Allowed) -> _Gap | None:
    line, n = w.guide["fruit_veg"], len(w.complete)
    if n < 3:
        return None
    unknown = sum((i["amount"].lower for i in w.items if i["day"] in w.complete
                   and i["group"] in (None, G.DISH) and i["amount"].lower >= _REAL_DISH_G), D(0)) / n
    if line.lower + unknown >= line.target:
        return None
    mine = [i for i in w.items if i["group"] == G.FRUIT_VEG and i["day"] in w.complete]
    by_meal = {m: sum((i["amount"].lower for i in mine if i["meal_type"] == m), D(0)) for m in _PLATE}
    meal = min(("dinner", "lunch", "breakfast"), key=lambda m: by_meal[m])
    fruit = [_food(i["name"]) for i in mine if i["amount"].lower >= 80 and i["meal_type"] in ("snack", "breakfast")]
    own = [f for f, _ in Counter(fruit).most_common(2)]
    choice = own or [f for f in ("apple", "clementine", "pear") if allowed(f, G.FRUIT_VEG)][:2]
    if not choice:
        return None

    def make(size: int) -> dict[str, Any]:
        return _step(
            "fruit_veg", size, metric=f"fruit_veg:{meal}", expect=D(130) * size / 7, unit="g a day", down=False,
            for_ai={"about": "fruit and vegetables",
                    "this_week": f"{_n(line.lower)} g a day, the least at {meal}" if mine else "none in the log",
                    "step": f"a fruit ({_and(choice, 'or')}) to finish {meal}, on {_times(size, 'day', 'days')}",
                    "moment": f"when you clear the plates after {meal}" if meal != "breakfast" else _MOMENT[meal]},
            why=("Your log has no fruit or vegetables this week" if not mine
                 else f"Your log has {_n(line.lower)} g of fruit and vegetables a day") + ". The French advice is "
                "5 portions of 80 g, 400 g in all.",
            figure={"kind": "meals", "family": "veg", "what": "fruit and vegetables", "unit": "g",
                    "rows": [{"label": m.capitalize(), "value": _n(by_meal[m] / n)} for m in _PLATE],
                    "grows": meal.capitalize()},
            source="guide",
        )

    return _Gap("fruit_veg", 1 - line.lower / line.target, min(_SMALL_STEP, _up((line.target - line.lower) * 7 / 130)), make)


# Typical portions and their protein, from the French food table (Ciqual).
_PROTEIN: dict[str, tuple[Option, ...]] = {
    "breakfast": (("2 eggs", G.EGGS, 14), ("150 g of fromage blanc", G.DAIRY, 11), ("50 g of hummus and bread", G.PULSES, 8)),
    "lunch": (("a tin of tuna", G.FISH, 21), ("150 g of chicken breast", G.POULTRY, 35), ("180 g of cooked lentils", G.PULSES, 18)),
    "dinner": (("180 g of cooked lentils", G.PULSES, 18), ("2 eggs", G.EGGS, 14), ("a tin of tuna", G.FISH, 21)),
}


def _protein(w: WeekLog, allowed: Allowed) -> _Gap | None:
    fact = w.facts.get("protein_vs_target")
    if not fact or fact["claim"] != "below":
        return None
    now, target = D(fact["values"]["recorded_upper"]), D(fact["values"]["target"])
    meals = {m: _a_day(w, Nutrient.PROTEIN, m) for m in _PLATE}
    meal = min(_PLATE, key=meals.__getitem__)
    own: dict[str, list] = defaultdict(list)
    for i in w.items:
        if i["meal_type"] == meal and _known(i, Nutrient.PROTEIN) >= 10 and allowed(i["name"], i["group"]):
            own[i["name"]].append(i)
    if own:
        best = max(own.values(), key=lambda xs: (len(xs), _known(xs[0], Nutrient.PROTEIN)))
        choice, grams = _serving(best[0]), int(_n(_known(best[0], Nutrient.PROTEIN)))
        days = len({i["day"] for i in best})
    else:
        fits = [x for x in _PROTEIN[meal] if allowed(x[0], x[1])]
        if not fits:
            return None
        choice, _, grams = fits[0]
        days = 0

    def make(size: int) -> dict[str, Any]:
        more = _times(size, f"more {_DAYS[meal][:-1] if meal != 'lunch' else 'lunch'}", f"more {_DAYS[meal]}")
        for_ai = {"about": "protein", "this_week": f"{meal} brings the least protein of the day",
                  "step": f"{choice} at {meal}, on {more}", "brings": f"{grams} g of protein each time",
                  "moment": _MOMENT[meal]}
        if days:
            one = _DAYS[meal][:-1] if meal != "lunch" else "lunch"
            for_ai["already_logged"] = f"already on {_times(days, one, _DAYS[meal])} this week, so an easy one to repeat"
        return _step(
            "protein", size, metric=f"protein:{meal}", expect=D(grams) * size / 7, unit="g a day", down=False,
            for_ai=for_ai,
            why=f"Protein is at {_n(now)} g a day, and your target is {_n(target)} g, a goal set above the "
                f"usual reference for adults. {meal.capitalize()} "
                f"brings {_n(meals[meal])} g of it.",
            figure={"kind": "meals", "family": "rest", "what": "protein", "unit": "g",
                    "rows": [{"label": m.capitalize(), "value": _n(meals[m])} for m in _PLATE],
                    "grows": meal.capitalize()},
            fact=fact,
        )

    return _Gap("protein", 1 - now / target, min(3, 7 - min(days, 6)), make)


_SNACKS: tuple[tuple[str, tuple[tuple[str, G], ...], int], ...] = (
    ("a handful of walnuts and a banana", (("walnuts", G.NUTS), ("banana", G.FRUIT_VEG)), 300),
    ("150 g of fromage blanc and a banana", (("fromage blanc", G.DAIRY), ("banana", G.FRUIT_VEG)), 220),
    ("wholemeal bread with hummus", (("wholemeal bread", G.WHOLEGRAIN), ("hummus", G.PULSES)), 250),
)


def _more_energy(w: WeekLog, allowed: Allowed, goal: str | None) -> _Gap | None:
    fact = w.facts.get("energy_vs_target")
    if not fact or fact["claim"] != "below" or goal not in ("maintain", "gain"):
        return None
    snack = next(((name, kcal) for name, foods, kcal in _SNACKS if all(allowed(*f) for f in foods)), None)
    if snack is None:
        return None
    now, target = D(fact["values"]["recorded_upper"]), D(fact["values"]["target"])

    def make(size: int) -> dict[str, Any]:
        return _step(
            "energy", size, metric="energy_kcal", expect=D(snack[1]) * size / 7, unit="kcal a day", down=False,
            for_ai={"about": "energy", "this_week": "the days are a little light on energy",
                    "step": f"an afternoon snack, {snack[0]}, on {_times(size, 'day', 'days')}",
                    "brings": f"about {snack[1]} kcal each time", "moment": _MOMENT["snack"]},
            why=f"Energy is at {_n(now)} kcal a day, and your target is {_n(target)} kcal.",
            fact=fact,
        )

    return _Gap("energy", (1 - now / target) * _ENERGY_WEIGHT, min(_SMALL_STEP, _up((target - now) * 7 / snack[1])), make)


# rule: topic, what it is called, the nutrient, and the foods it is never cut from
_HEALTHY = frozenset({G.FRUIT_VEG, G.PULSES, G.NUTS, G.FISH, G.OILY_FISH, G.EGGS, G.WHOLEGRAIN})
_LESS_OF: dict[str, tuple[str, str, Nutrient, frozenset[G]]] = {
    "sugars_daily": ("sugars", "sugar", Nutrient.SUGARS, _HEALTHY | {G.DAIRY, G.STARCH}),
    "salt_daily": ("salt", "salt", Nutrient.SALT, frozenset({G.FRUIT_VEG, G.WHOLEGRAIN})),
    "saturated_fat_vs_limit": ("saturated_fat", "saturated fat", Nutrient.SATURATED_FAT, _HEALTHY),
    "energy_vs_target": ("energy", "energy", Nutrient.ENERGY_KCAL, (_HEALTHY - {G.WHOLEGRAIN}) | {G.DAIRY, G.POULTRY}),
}


def _less_of(rule: str, w: WeekLog, goal: str | None) -> _Gap | None:
    """Half the usual amount of the one food that brings the most, or a lighter version of it."""
    fact = w.facts.get(rule)
    topic, about, nutrient, spared = _LESS_OF[rule]
    if not fact or fact["claim"] not in ("exceeds", "above") or (topic == "energy" and goal == "gain"):
        return None
    values = fact["values"]
    if fact["claim"] == "exceeds":
        over = D(values["recorded_lower"]) / D(values["threshold"]) - 1
        limit = f"The reference is {values['threshold']} g a day at most"
        shown = (f"went over {values['threshold']} g on {_times(len(fact['days']), 'day', 'days')}, "
                 f"up to {_n(D(values['recorded_lower']), '0.1' if topic == 'salt' else '1')} g")
    else:
        over = D(values["recorded_lower"]) / D(values["target"]) - 1
        unit = values["unit"]
        limit = (f"Your target is {values['target']} {unit}" if topic == "energy"
                 else f"The reference is {values['target']} {unit} a day at most")
        shown = f"is at {values['recorded_lower']} {unit} a day"
    days = set(fact["days"])
    by_food: dict[str, Decimal] = defaultdict(Decimal)
    total = D(0)
    for i in w.items:
        if i["day"].isoformat() in days:
            total += _known(i, nutrient)
            if i["group"] not in spared | _DRINKS:
                by_food[i["name"]] += _known(i, nutrient)
    # Under a tenth is spread over many foods: no single one to change.
    enough = [f for f, brought in by_food.items() if total and brought / total >= D("0.1")]
    if not enough:
        return None
    # Energy: a cake is cut before the bread or the pasta.
    basics = {i["name"] for i in w.items if i["group"] in (G.STARCH, G.WHOLEGRAIN)}
    name = max(enough, key=lambda f: (topic != "energy" or f not in basics, by_food[f]))
    mine = [i for i in w.items if i["name"] == name]
    uses = len({i["meal_id"] for i in mine})
    meal = Counter(i["meal_type"] for i in mine).most_common(1)[0][0]
    food, amount = _food(name), sum((i["amount"].lower for i in mine), D(0))
    contributor = next((c["id"] for c in fact.get("contributors") or [] if c["name"] == name), None)
    # The finder of swaps has already checked them against the client's food rules.
    swap = next((s for s in fact["swaps"] if s["for"] == contributor), None)

    def make(size: int) -> dict[str, Any]:
        step = (f"{swap['name']} in place of the {food}" if swap
                else f"half the usual amount of {food}") + f", {_times(size, 'time', 'times')}"
        return _step(
            topic, size, metric=f"food:{name}", unit="g", down=True, seen=f"less {food}",
            expect=amount / uses * size * (D(1) if swap else D("0.5")),
            for_ai={"about": about, "this_week": f"{food} brings the most {about}, on {_times(uses, 'occasion', 'occasions')}",
                    "step": step, "moment": _MOMENT[meal]},
            why=f"Your {about} {shown}. {limit}. Among the foods that can change, the most comes "
                f"from {food}.",
            fact=fact, source=fact.get("card_id"), food=food,
        )

    weight = _ENERGY_WEIGHT if topic == "energy" and goal == "lose" else D(1)
    gap = _Gap(topic, min(over * weight, _MOST), min(_SMALL_STEP, _up(D(uses) / 2)), make)
    # One day a little over is not a habit.
    return None if fact["claim"] == "exceeds" and len(days) < 2 else gap


def _gaps(w: WeekLog, allowed: Allowed, goal: str | None) -> list[_Gap]:
    if not w.complete:
        return []
    sweet = _sweet_drinks(w)
    found = [
        sweet, *(_less_meat(t, w, allowed) for t in _LESS_MEAT),
        _fruit_veg(w, allowed), *(_more_of(t, w, allowed) for t in _MORE_OF),
        _protein(w, allowed), _more_energy(w, allowed, goal),
        # The drinks step already takes this sugar and this energy out.
        *(_less_of(r, w, goal) for r in _LESS_OF
          if not (sweet and r in ("sugars_daily", "energy_vs_target"))),
    ]
    real = [g for g in found if g is not None and g.score >= _WORTH_IT and g.full > 0]
    return sorted(real, key=lambda g: -g.score)


# --- what to keep ----------------------------------------------------------------------------

_KEEP = {  # what it is called, its unit, the advice
    "fruit_veg": ("fruit and vegetables", "g a day", "400 g a day"),
    "pulses": ("lentils, chickpeas and beans", "meal", "2 meals a week"),
    "fish": ("fish", "meal", "2 meals a week"),
    "wholegrain": ("whole grains", "day", "every day"),
    "nuts": ("unsalted nuts", "day", "every day"),
}


def _wins(weeks: Sequence[WeekLog], allowed: Allowed) -> list[dict[str, Any]]:
    now = weeks[-1]
    out: list[tuple[int, dict[str, Any]]] = []

    def add(rank: int, topic: str, **facts: str) -> None:
        out.append((rank, {"topic": topic, "for_ai": facts, "source": "guide" if topic in _KEEP else None}))

    if all(len(w.complete) >= _MIN_DAYS for w in weeks):
        rising = {"fruit_veg": [measure("fruit_veg", w) for w in weeks]}
        if (now.facts.get("protein_vs_target") or {}).get("claim") == "below":
            rising["protein"] = [measure("protein", w) for w in weeks]
        for topic, (a, b, c) in rising.items():
            if a > 0 and b >= a * D("1.05") and c >= b * D("1.05"):
                add(0, topic, about=_KEEP[topic][0] if topic in _KEEP else topic,
                    trend=f"up two weeks in a row: {_n(a)} g, then {_n(b)} g, now {_n(c)} g a day")
    for topic, (about, unit, advice) in _KEEP.items():
        line = now.guide.get(topic)
        if line is None or line.lower < line.target or not allowed(about, G(topic)):
            continue

        def count(d: Decimal, unit: str = unit) -> str:
            return f"{_n(d)} {unit}" if unit.startswith("g ") else _times(int(d), unit, f"{unit}s")

        before = weeks[-2].guide.get(topic)
        new = before is not None and len(weeks[-2].complete) >= _MIN_DAYS and before.lower < before.target
        facts = {"about": about, "this_week": count(line.lower), "french_advice": advice,
                 "compared": "above the French advice" if line.lower > line.target else "what the French advice asks"}
        if new:
            facts["last_week"] = count(before.lower)
        add(1 if new else 2, topic, **facts)
    salt = now.facts.get("salt_daily")
    if salt and salt["claim"] == "within":
        add(3, "salt", about="salt", this_week="under the limit of 5 g on every complete day")
    return [win for _, win in sorted(out, key=lambda x: x[0])]


# --- the choice ------------------------------------------------------------------------------


def _follow_up(last: Mapping[str, Any] | None, before: WeekLog, now: WeekLog) -> dict[str, Any] | None:
    """What became of the step the client said they would try. None when it cannot be told."""
    if not last or last["metric"] == "drinks":  # from before steps kept their meal
        return None
    days = (_can_show(last["metric"], before), _can_show(last["metric"], now))
    if min(days) < _MIN_DAYS or abs(days[0] - days[1]) > 1:
        return None
    was, is_ = measure(last["metric"], before), measure(last["metric"], now)
    where = f" at {_AT[meal]}" if (meal := _meal_of(last["metric"])) else ""
    return {
        **last, "result": step_result(was, is_, D(last["expect"]), down=last["down"]),
        "numbers": f"{_n(is_)} {last['unit']}{where}, against {_n(was)} the week before",
    }


_NEXT = {("not_yet", True): "this step is smaller", ("not_yet", False): "a different step this week",
         ("partly", True): "the same step again", ("partly", False): "another step this week",
         ("done", True): "the next step", ("done", False): "the next step"}


def choose(
    weeks: Sequence[WeekLog], *, allowed: Allowed = lambda name, group: True,
    goal: str | None = None, last: Mapping[str, Any] | None = None,
    last_win: str | None = None, declined: frozenset[str] | set[str] = frozenset(),
) -> dict[str, Any]:
    """``weeks``: two weeks ago, last week, this week. ``last`` is the step the client agreed to
    (``topic, metric, expect, days, unit, down, text``)."""
    now = weeks[-1]
    follow = _follow_up(last, weeks[-2], now)
    result, topic = (follow["result"], follow["topic"]) if follow else (None, None)
    gaps = [g for g in _gaps(now, allowed, goal) if g.topic not in declined
            and not (result == "not_yet" and g.topic == topic and follow["days"] <= 1)]
    main = second = None
    if gaps:
        first = next((g for g in gaps if g.topic == topic and result in ("not_yet", "partly")), gaps[0])
        size = first.full
        if first.topic == topic and result == "not_yet":
            size = min(size, 3 if follow["days"] > 3 else 1)
        elif first.topic == topic and result == "partly":
            size = min(size, follow["days"])
        main = first.make(size)
        same = [g.topic for w in weeks[:-1] for g in _gaps(w, allowed, goal)].count(first.topic)
        if same == len(weeks) - 1 and follow is None:
            main["why"] += f" It was the same in the {same} weeks before."
        rest = [g.make(g.full) for g in gaps if g is not first]
        second = next((s for s in rest if s["food"] is None or s["food"] != main["food"]), None)
        if second:
            light = (now.facts.get("energy_vs_target") or {}).get("claim") == "below" and goal != "lose"
            if main["topic"] == "sugary_drinks" and light and second["topic"] in ("protein", "energy"):
                second["why"] += f" It also makes up for some of the calories of the {main['for_ai']['about']}."
    if follow:
        follow["for_ai"] = {
            "step": follow["text"], "numbers": follow["numbers"],
            "result": {"done": "done", "partly": "partly done", "not_yet": "not in the log yet"}[result],
            "now": _NEXT[result, main["topic"] == topic] if main else "nothing else needs changing",
        }
    wins = [w for w in _wins(weeks, allowed) if not (main and w["topic"] == main["topic"])]
    win = next((w for w in wins if w["topic"] != last_win), wins[0] if wins else None)
    return {"last": follow, "main": main, "second": second, "win": win}
