from datetime import date
from decimal import Decimal

from app.domain.food_groups import FoodGroup as G
from app.domain.food_guide import GuideItem
from app.domain.next_meal import Dish, DishFood, Need, judge, meal_kcal, suggest
from app.domain.values import Nutrient as N
from app.domain.values import Range

D = Decimal
TUESDAY = date(2026, 12, 29)
KCAL = D(650)


def dish(id, name, foods, kcal=600, salt="1", fibre="5", protein="25", sat="3", sugars="8"):
    values = {N.ENERGY_KCAL: kcal, N.SALT: salt, N.FIBRE: fibre, N.PROTEIN: protein,
              N.SATURATED_FAT: sat, N.SUGARS: sugars}
    return Dish(id, name, tuple(DishFood("x", g, D(x), {}) for g, x in foods),
                {n: None if v is None else Range.point(D(v)) for n, v in values.items()})


SALMON = dish(1, "Salmon", [(G.OILY_FISH, 130), (G.FRUIT_VEG, 150)])
LENTILS = dish(2, "Lentils", [(G.PULSES, 200), (G.FRUIT_VEG, 150)], fibre="15")
SAUSAGE = dish(3, "Sausage", [(G.PROCESSED_MEAT, 160), (G.STARCH, 200)], salt="4", sat="14")
CHICKEN = dish(4, "Chicken", [(G.POULTRY, 120), (G.STARCH, 200)])


def need(week=(), kcal=KCAL, eaten=None, recent=()):
    return Need(TUESDAY, kcal, D(28), D(60), eaten or {}, list(week), frozenset(recent))


def ate(n, group, grams=130):
    return [GuideItem(TUESDAY, -10 - i, "x", group, Range.point(D(grams))) for i in range(n)]


def names(suggestions):
    return [s.dish.name for s in suggestions]


def test_what_the_week_misses_comes_first_with_its_reason():
    first = suggest([CHICKEN, SAUSAGE, LENTILS], need())[0]
    assert first.dish is LENTILS
    assert "Pulses: makes 1 of 2 this week." in first.reasons


def test_fish_stops_counting_once_the_week_has_enough():
    before, after = judge(SALMON, need()), judge(SALMON, need(ate(2, G.OILY_FISH)))
    assert before.score > after.score
    assert not any("ish" in r for r in after.reasons)


def test_passing_a_limit_is_said_and_costs_points():
    calm, salty = judge(SAUSAGE, need()), judge(SAUSAGE, need(eaten={N.SALT: D(3)}))
    assert any(c.startswith("4.0 g of salt: with today's 3.0 g") for c in salty.cautions)
    assert salty.score < calm.score
    assert any("150 g a week limit for processed meat" in c for c in calm.cautions)


def test_the_serving_follows_the_calories_left():
    assert judge(CHICKEN, need(kcal=D(900))).scale == D("1.5")
    assert judge(CHICKEN, need(kcal=D(900))).kcal == 900
    assert judge(CHICKEN, need(kcal=None)).scale == 1


def test_unknown_values_are_never_read_as_zero():
    assert judge(dish(5, "Mystery", [(None, 300)], kcal=None), need()) is None
    unsure = judge(dish(6, "Stew", [(G.POULTRY, 120)], salt=None), need())
    assert "Its salt is not fully known." in unsure.cautions


def test_the_three_ideas_differ_and_skip_what_was_just_eaten():
    more_lentils = dish(7, "Lentil soup", [(G.PULSES, 200), (G.FRUIT_VEG, 140)], fibre="15")
    shown = names(suggest([LENTILS, more_lentils, SALMON], need(), count=2))
    assert sorted(shown) == ["Lentils", "Salmon"]
    assert names(suggest([LENTILS, more_lentils], need(recent=["Lentils"]), 1)) == ["Lentil soup"]


def test_a_meal_gets_its_share_of_what_is_left():
    assert meal_kcal(D(2000), D(0), "breakfast") == 500
    assert meal_kcal(D(2000), D(1400), "dinner") == 600
    assert meal_kcal(D(2000), D(2500), "dinner") == 0
    # Nothing is kept for a dinner that is already logged.
    assert meal_kcal(D(2000), D(1500), "snack", frozenset({"lunch", "dinner"})) == 500
