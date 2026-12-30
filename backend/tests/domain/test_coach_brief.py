"""What the weekly note is about is decided by rules, before any model is asked."""

from decimal import Decimal

from app.domain.coach_brief import choose, step_result
from evals.coach.note_weeks import week

# A day with nothing to fix: the food guide is met and the targets are close.
GOOD = {
    "breakfast": ["Bread, wholemeal", "Yogurt, plain", "Walnut, kernel, dried"],
    "lunch": ["Lentil, cooked", "Chicken, breast, raw", "Tomato, raw x 2", "Pasta, cooked"],
    "dinner": ["Salmon, cooked", "Carrot, raw", "Bread, wholemeal", "Pasta, cooked"],
    "snack": ["Apple, raw"],
}


def _with(**extra):
    return {m: [*GOOD.get(m, []), *extra.get(m, [])] for m in GOOD}


def _without(*foods):
    return {m: [f for f in xs if f.partition(" x ")[0] not in foods] for m, xs in GOOD.items()}


def _brief(meals, **kw):
    this = week(meals, **{k: v for k, v in kw.items() if k in ("days_logged", "kcal", "protein")})
    return choose([week(meals, weeks_ago=2), week(meals, weeks_ago=1), this],
                  **{k: v for k, v in kw.items() if k not in ("days_logged", "kcal", "protein")})


JUICE = _with(lunch=["Orange juice"], dinner=["Orange juice"])


def test_the_biggest_problem_comes_first_with_its_meal_and_its_count():
    main = _brief(JUICE)["main"]
    assert main["topic"] == "sugary_drinks" and main["days"] == 7
    assert "14 juices" in main["for_ai"]["this_week"]
    assert "every lunch and every dinner" in main["for_ai"]["this_week"]
    assert "at every dinner" in main["for_ai"]["step"] and "water" in main["for_ai"]["step"]
    # The numbers are written by the app: 14 x 330 ml, and 7 x 31.35 g of sugar left out.
    assert "4.6 litres" in main["why"] and "about 220 g of sugar" in main["why"]
    assert "the 2 weeks before" in main["why"]
    assert [r["label"] for r in main["figure"]["rows"]] == ["Lunch", "Dinner"]
    assert main["figure"]["rows"][1]["days"] == [1] * 7


def test_a_step_is_no_bigger_than_the_problem():
    week_ = {i: _with(dinner=["Orange juice x 2"] if i < 3 else []) for i in range(7)}
    main = _brief(week_)["main"]  # three evenings over a glass: those three, not the whole week
    assert main["topic"] == "sugary_drinks" and main["days"] == 3
    one = {i: _with(dinner=["Orange juice x 2"] if i < 1 else []) for i in range(7)}
    assert (_brief(one)["main"] or {"topic": None})["topic"] != "sugary_drinks"  # one evening is no habit


def test_nearly_every_dinner_becomes_every_dinner():
    main = _brief(_with(dinner=["Orange juice x 3"]))["main"]  # 6 dinners would be enough
    assert main["days"] == 7 and "at every dinner" in main["for_ai"]["step"]


def test_a_near_miss_is_not_a_problem():
    six_days = {i: GOOD if i < 6 else _without("Walnut, kernel, dried") for i in range(7)}
    brief = _brief(six_days)
    assert brief["main"] is None and brief["second"] is None
    assert brief["win"] is not None


def test_missing_foods_become_one_more_meal():
    main = _brief(_without("Lentil, cooked"))["main"]
    assert main["topic"] == "pulses" and main["days"] == 1
    assert "lentils" in main["for_ai"]["step"]


def test_a_food_the_client_avoids_is_never_proposed():
    fishless = _without("Salmon, cooked")
    assert _brief(fishless)["main"]["topic"] == "fish"
    allowed = lambda name, group: group not in ("fish", "oily_fish")
    brief = _brief(fishless, allowed=allowed)
    assert all(x is None or x["topic"] != "fish" for x in (brief["main"], brief["second"]))


def test_protein_uses_the_clients_own_breakfast():
    days = {i: {"breakfast": ["Egg, hard-boiled"] if i < 2 else ["Apple, raw"],
                "lunch": ["Chicken, breast, raw", "Tomato, raw x 2", "Lentil, cooked"],
                "dinner": ["Salmon, cooked", "Carrot, raw", "Bread, wholemeal"],
                "snack": ["Walnut, kernel, dried"]} for i in range(7)}
    brief = _brief(days, protein=150, kcal=1300)
    step = next(x for x in (brief["main"], brief["second"]) if x and x["topic"] == "protein")
    assert "2 eggs" in step["for_ai"]["step"] and "breakfast" in step["for_ai"]["step"]
    assert "already on 2 mornings this week" in step["for_ai"]["already_logged"]


def test_the_second_idea_says_that_it_makes_up_for_the_juice():
    brief = _brief(JUICE, kcal=3600, goal="maintain")
    assert brief["main"]["topic"] == "sugary_drinks" and brief["second"]["topic"] == "energy"
    assert "juice" in brief["second"]["why"]
    assert _brief(JUICE, kcal=3600, goal="lose")["second"] is None


def _last(size=7, topic="sugary_drinks", metric="drinks:dinner", expect="7"):
    return {"topic": topic, "metric": metric, "expect": expect, "days": size, "unit": "drinks",
            "down": True, "text": "fewer juices at dinner"}


def _after(this):
    """This week's log, after two weeks of juice at lunch and at dinner."""
    return choose([week(JUICE, weeks_ago=2), week(JUICE, weeks_ago=1), week(this)], last=_last())


def test_a_step_that_did_not_happen_comes_back_smaller():
    brief = _brief(JUICE, last=_last())
    assert brief["last"]["result"] == "not_yet"
    assert brief["main"]["topic"] == "sugary_drinks" and brief["main"]["days"] == 3
    assert _brief(JUICE, last=_last(size=3, expect="3"))["main"]["days"] == 1


def test_the_smallest_step_that_did_not_happen_makes_room_for_another():
    brief = _brief(JUICE, last=_last(size=1, expect="1"))
    assert brief["last"]["result"] == "not_yet"
    assert brief["main"] is None or brief["main"]["topic"] != "sugary_drinks"


def test_a_step_that_happened_is_told_with_its_numbers():
    brief = _after(_with(lunch=["Orange juice"]))
    assert brief["last"]["result"] == "done"
    assert brief["last"]["for_ai"]["numbers"] == "0 drinks at dinner, against 7 the week before"


def test_a_change_at_another_meal_is_not_credited():
    """Juice gone from lunch, still there at every dinner: the dinner step has not happened."""
    brief = _after(_with(dinner=["Orange juice"]))
    assert brief["last"]["result"] == "not_yet"
    assert brief["last"]["for_ai"]["numbers"] == "7 drinks at dinner, against 7 the week before"


def test_a_step_is_told_by_what_the_log_shows():
    """The log counts the juices left out. It does not show the water, so nothing says it does."""
    main = _brief(JUICE)["main"]
    assert main["metric"] == "drinks:dinner" and main["seen"] == "fewer juices at dinner"


def test_dinners_that_are_not_in_the_log_prove_nothing():
    dinners = {i: {m: f for m, f in GOOD.items() if m != "dinner" or i < 3} for i in range(7)}
    assert _after(dinners)["last"] is None
    # Steps stored before they kept their meal cannot be followed up either.
    assert _brief(GOOD, last=_last(metric="drinks"))["last"] is None


def test_protein_is_followed_up_at_its_own_meal():
    step = {"topic": "protein", "metric": "protein:breakfast", "expect": "6", "days": 3, "unit": "g a day",
            "down": False, "text": "2 eggs at breakfast"}
    weeks = lambda this: choose([week(GOOD, weeks_ago=2), week(GOOD, weeks_ago=1), week(this)], last=step)["last"]
    assert weeks(_with(breakfast=["Egg, hard-boiled"]))["result"] == "done"
    assert weeks(_with(dinner=["Egg, hard-boiled"]))["result"] == "not_yet"


def test_part_of_a_step_keeps_the_same_step():
    some = {i: _with(lunch=["Orange juice"], dinner=["Orange juice"] if i < 4 else []) for i in range(7)}
    brief = _after(some)
    assert brief["last"]["result"] == "partly" and brief["main"]["topic"] == "sugary_drinks"


def test_weeks_logged_unequally_are_not_compared():
    assert _brief(JUICE, days_logged=4, last=_last())["last"] is None


def test_a_swap_from_the_shop_is_named_with_the_food_it_replaces():
    this = week(_with(snack=["Biscuits, chocolate x 3"], lunch=["Cheese, Comté"]), kcal=2700)
    fact = this.facts["saturated_fat_vs_limit"]
    fact["contributors"] = [{"id": "C1", "name": "Biscuits, chocolate"}, {"id": "C2", "name": "Cheese, Comté"}]
    fact["swaps"] = [{"id": "S1", "for": "C1", "name": "Petit Beurre Lune"}]
    brief = choose([this, this, this])
    step = next(x for x in (brief["main"], brief["second"]) if x and x["topic"] == "saturated_fat")
    assert step["for_ai"]["step"].startswith("Petit Beurre Lune in place of the biscuits")


def test_advice_that_was_not_for_the_client_is_left_out():
    brief = _brief(JUICE, declined={"sugary_drinks"})
    assert all(x is None or x["topic"] != "sugary_drinks" for x in (brief["main"], brief["second"]))


def test_a_rising_trend_is_the_thing_to_keep():
    weeks = [week(_without("Tomato, raw", "Carrot, raw"), weeks_ago=2),
             week(_without("Tomato, raw"), weeks_ago=1), week(GOOD)]
    win = choose(weeks)["win"]
    assert win["topic"] == "fruit_veg"
    assert win["for_ai"]["trend"] == "up two weeks in a row: 150 g, then 250 g, now 490 g a day"
    # Not the same praise two weeks in a row when there is another.
    assert choose(weeks, last_win="fruit_veg")["win"]["topic"] != "fruit_veg"


def test_a_new_habit_starts_small_enough_to_keep():
    main = _brief(_without("Tomato, raw", "Carrot, raw"))["main"]
    assert main["topic"] == "fruit_veg" and main["days"] == 4


def test_energy_over_target_starts_with_the_treats_and_only_when_it_is_a_problem():
    treats = _with(snack=["Biscuits, chocolate x 3"])
    main = _brief(treats, goal="lose", kcal=1900)["main"]
    assert main["topic"] == "energy" and "biscuits" in main["for_ai"]["step"]
    gaining = _brief(treats, goal="gain", kcal=1900)
    assert all(x is None or x["topic"] != "energy" for x in (gaining["main"], gaining["second"]))


def test_a_food_that_never_came_up_is_said_in_words():
    main = _brief(_without("Walnut, kernel, dried"))["main"]
    assert main["for_ai"]["this_week"] == "no day with unsalted nuts"
    assert main["why"].startswith("Your log has no day with unsalted nuts.")


def test_no_fruit_or_vegetables_at_all_is_said_in_words():
    main = _brief({"lunch": ["Pasta, cooked"], "dinner": ["Lentil, cooked", "Salmon, cooked"]})["main"]
    assert main["topic"] == "fruit_veg" and main["for_ai"]["this_week"] == "none in the log"
    assert main["why"].startswith("Your log has no fruit or vegetables this week.")


def test_the_second_idea_is_about_another_food():
    """Biscuits bring the most energy and the most saturated fat: one idea about them is enough."""
    brief = _brief(_with(snack=["Biscuits, chocolate x 3"]), goal="lose", kcal=1900)
    assert brief["main"]["food"] == "biscuits"
    assert brief["second"] is None or brief["second"]["food"] != "biscuits"


def test_a_food_the_client_avoids_is_not_praised():
    no_plants = lambda name, group: group not in ("nuts", "fruit_veg", "pulses")
    assert _brief(GOOD, allowed=no_plants)["win"]["topic"] in ("fish", "wholegrain")


def test_step_result():
    D = Decimal
    assert step_result(D(14), D(7), D(7), down=True) == "done"
    assert step_result(D(14), D(11), D(7), down=True) == "partly"
    assert step_result(D(14), D(14), D(7), down=True) == "not_yet"
    assert step_result(D(1), D(2), D(1), down=False) == "done"


def test_nothing_logged_gives_nothing():
    empty = week({}, days_logged=0)
    assert choose([empty, empty, empty]) == {"last": None, "main": None, "second": None, "win": None}


def test_next_weeks_drawing_adds_the_step_and_no_more():
    # Fish at two meals of the same day, none of it oily: one day in the drawing, not two.
    bare = _without("Salmon, cooked")
    tuna = "Tuna, canned in brine, drained"
    twice = {i: {**bare, **({m: [*bare[m], tuna] for m in ("lunch", "dinner")} if i == 2 else {})} for i in range(7)}
    main = _brief(twice)["main"]
    assert main["topic"] == "fish" and main["days"] == 1
    assert sum(main["figure"]["rows"][0]["days"]) == 1 and main["figure"]["next"]["days"] == 2
