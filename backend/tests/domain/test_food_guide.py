from datetime import date, timedelta
from decimal import Decimal

from app.domain.food_groups import FoodGroup as G
from app.domain.food_guide import GuideItem, days_brought, evaluate_guide
from app.domain.values import Range

D = Decimal
MON = date(2026, 10, 12)
ALL = {MON + timedelta(days=i) for i in range(7)}


def item(offset, name, group, grams, meal=None):
    return GuideItem(MON + timedelta(days=offset), meal if meal is not None else offset * 10,
                     name, group, Range.point(D(grams)))


def line(items, key, complete=ALL):
    return next(x for x in evaluate_guide(items, complete) if x.key == key)


def test_counting_meals_not_items():
    items = [item(0, "Lentils", G.PULSES, 150, meal=1), item(0, "Chickpeas", G.PULSES, 80, meal=1)]
    assert line(items, "pulses").lower == 1
    assert line(items, "pulses").status == "not_met"
    items.append(item(3, "Lentils", G.PULSES, 150))
    assert line(items, "pulses").status == "met"
    assert line(items, "pulses").foods == ("Lentils", "Chickpeas")


def test_a_garnish_is_not_a_serving():
    assert line([item(0, "Chickpeas", G.PULSES, 10)], "pulses").lower == 0


def test_not_met_needs_the_whole_week_and_no_unknown_food():
    items = [item(0, "Salmon", G.OILY_FISH, 120)]
    assert line(items, "fish").status == "not_met"
    assert line(items, "oily_fish").status == "met"
    # Tuesday is not complete: fish may have been eaten then.
    assert line(items, "fish", ALL - {MON + timedelta(days=1)}).status == "open"
    # A dish without a known content may hold fish.
    assert line([*items, item(2, "Homemade pie", None, 300)], "fish").status == "open"


def test_limit_over_on_the_lower_end_and_within_only_when_certain():
    ham = [item(d, "Ham", G.PROCESSED_MEAT, 60) for d in range(3)]
    over = line(ham, "processed_meat", set())
    assert (over.status, over.lower) == ("over", 180)  # certain even in a partial week
    assert line(ham[:2], "processed_meat").status == "within"
    assert line(ham[:2], "processed_meat", set()).status == "open"
    assert line([*ham[:2], item(4, "Pizza", G.DISH, 300)], "processed_meat").status == "open"


def test_fruit_and_vegetables_average_over_complete_days_only():
    items = [item(0, "Apple", G.FRUIT_VEG, 450), item(1, "Carrots", G.FRUIT_VEG, 100)]
    got = line(items, "fruit_veg", {MON})
    assert (got.lower, got.status) == (450, "met")
    assert line(items, "fruit_veg", {MON, MON + timedelta(days=1)}).status == "not_met"
    assert line(items, "fruit_veg", set()).status == "open"


def test_juice_counts_as_a_sugary_drink():
    items = [item(d, "Orange juice", G.JUICE, 250) for d in range(7)]
    assert line(items, "sugary_drinks").status == "over"


def test_each_day_shows_what_it_brought():
    items = [
        item(0, "Lentils", G.PULSES, 150, meal=1), item(0, "Hummus", G.PULSES, 10, meal=2),
        item(0, "Apple", G.FRUIT_VEG, 150), item(0, "Carrots", G.FRUIT_VEG, 100),
        item(2, "Oats", G.WHOLEGRAIN, 60), item(2, "Oats", G.WHOLEGRAIN, 60, meal=22),
        item(3, "Salmon", G.OILY_FISH, 120),
    ]
    marks = days_brought(items, sorted(ALL))
    assert [m.amount for m in marks["fruit_veg"]] == [250, 0, 0, 0, 0, 0, 0]
    assert [m.amount for m in marks["pulses"]] == [1, 0, 0, 0, 0, 0, 0]
    assert marks["pulses"][0].foods == ("Lentils",)  # the garnish is not a serving
    assert [m.amount for m in marks["wholegrain"]] == [0, 0, 1, 0, 0, 0, 0]  # a day counts once
    assert marks["fish"][3].amount == marks["oily_fish"][3].amount == 1
    assert marks["fish"][0].day == MON


def test_drinks_are_judged_by_the_day_not_by_the_week():
    litre = [item(0, "Orange juice", G.JUICE, 1000)]
    spread = [item(n, "Orange juice", G.JUICE, 140) for n in range(7)]
    one, seven = line(litre, "sugary_drinks"), line(spread, "sugary_drinks")
    assert one.lower == seven.lower + 20 == 1000
    assert (one.status, one.days_over, one.excess) == ("over", 1, 800)
    assert (seven.status, seven.days_over, seven.excess) == ("within", 0, 0)
    # A glass is allowed, a drop more is not; an open day or an unknown food can hide another.
    assert line([item(0, "Cola", G.SUGARY_DRINK, 200)], "sugary_drinks").status == "within"
    assert line([item(0, "Cola", G.SUGARY_DRINK, 201)], "sugary_drinks").status == "over"
    assert line(spread, "sugary_drinks", ALL - {MON}).status == "open"
    assert line([*spread, item(2, "Home-made drink", None, 300)], "sugary_drinks").status == "open"


def test_grams_read_as_millilitres_are_marked():
    exact = item(0, "Cola", G.SUGARY_DRINK, 150)
    assert not line([exact], "sugary_drinks").approx
    assert line([exact, GuideItem(MON, 1, "Juice", G.JUICE, Range.point(D(10)), approx=True)], "sugary_drinks").approx
