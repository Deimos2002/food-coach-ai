from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.domain.food_groups import FoodGroup as G
from app.domain.food_guide import GuideItem
from app.domain.values import Range
from evals.trial.measure import (
    chance,
    day_vectors,
    score,
    trial_weeks,
    unknown_share,
    verdict,
)

MON = date(2027, 1, 4)


def item(day: int, group: G | None, grams: int, meal: int = 0) -> GuideItem:
    return GuideItem(MON + timedelta(days=day), day * 4 + meal, "x", group,
                     Range.point(Decimal(grams)))


def perfect(day: int) -> list[GuideItem]:
    return [item(day, G.FRUIT_VEG, 400), item(day, G.WHOLEGRAIN, 60), item(day, G.NUTS, 15),
            item(day, G.PULSES, 100, 1), item(day, G.OILY_FISH, 100, 2)]


def scored(items: list[GuideItem], days: range) -> float:
    return score(list(day_vectors(items, {MON + timedelta(days=d) for d in days}).values()))


def test_a_perfect_week_scores_nine_and_five_days_of_it_too():
    assert scored([i for d in range(7) for i in perfect(d)], range(7)) == 9
    assert scored([i for d in range(5) for i in perfect(d)], range(5)) == 9


def test_eating_nothing_the_guide_asks_for_leaves_only_the_three_limits():
    assert scored([item(0, G.RED_MEAT, 50)], range(7)) == 3


def test_a_limit_passed_twice_over_counts_for_half():
    # 1000 g of red meat in the week, the limit is 500 g.
    assert scored([item(d, G.RED_MEAT, 200) for d in range(5)], range(7)) == 2.5


def test_food_on_a_day_that_is_not_complete_does_not_count():
    assert scored([item(6, G.FRUIT_VEG, 4000)], range(5)) == 3


def test_unknown_share_counts_foods_without_a_group_and_mixed_dishes():
    items = [item(0, G.DISH, 300), item(0, None, 50), item(0, G.NUTS, 10), item(1, None, 1)]
    assert unknown_share(items, {MON}) == 2 / 3


def test_chance_is_low_for_a_real_change_and_high_for_none():
    bad, good = [[0.0] * 9] * 7, [[1000.0] * 6 + [0.0] * 3] * 14
    assert chance(bad, good) < 0.01
    assert chance(good[:7], good) == 1


def test_verdict_needs_enough_days_the_same_logging_and_a_change_beyond_chance():
    good = {"complete": [6, 6, 6, 5], "gain": 1.4, "chance": 0.02, "unknown": (0.1, 0.12)}
    assert verdict(**good).startswith("PASS")
    assert verdict(**{**good, "gain": 0.6}).startswith("NOT SHOWN")
    assert verdict(**{**good, "chance": 0.3}).startswith("NOT SHOWN")
    assert verdict(**{**good, "complete": [6, 6, 4, 5]}).startswith("NO ANSWER")
    assert verdict(**{**good, "unknown": (0.4, 0.1)}).startswith("NO ANSWER")


def test_a_week_of_illness_can_be_left_out_but_every_week_starts_on_a_monday():
    weeks = trial_weeks(["2027-01-04", "2027-01-18", "2027-01-25", "2027-02-01"])
    assert (weeks[0][0], weeks[1][0], weeks[3][-1]) == (MON, date(2027, 1, 18), date(2027, 2, 7))
    for bad in (["2027-01-04"], ["2027-01-05", "2027-01-11", "2027-01-18", "2027-01-25"],
                ["2027-01-11", "2027-01-04", "2027-01-18", "2027-01-25"]):
        with pytest.raises(SystemExit):
            trial_weeks(bad)
