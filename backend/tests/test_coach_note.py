"""The note: what is asked of the model, and what its answer must pass before it is shown."""

import json
from pathlib import Path

import pytest

from app.coach import note
from app.domain.coach_brief import choose
from app.domain.food_rules import Rules
from evals.coach.note_weeks import week

JUICE = {
    "breakfast": ["Bread, wholemeal", "Yogurt, plain", "Walnut, kernel, dried"],
    "lunch": ["Lentil, cooked", "Chicken, breast, raw", "Tomato, raw x 2", "Orange juice"],
    "dinner": ["Salmon, cooked", "Carrot, raw", "Bread, wholemeal", "Orange juice"],
    "snack": ["Apple, raw"],
}
STEP = {"topic": "sugary_drinks", "metric": "drinks:dinner", "expect": "7", "days": 7, "unit": "drinks",
        "down": True, "text": "fewer juices at dinner"}
GOOD = {
    "opening": "There is juice at every lunch and every dinner: 14 this week.",
    "main": {"title": "Water with dinner",
             "do": "Pour water, still or sparkling with a slice of lemon, at every dinner in place of the juice.",
             "when": "When you set the table for dinner, put the water jug on it."},
    "keep": "Fruit and vegetables are at 490 g a day, above the 400 g of the French advice.",
}


def _brief(**kw):
    return choose([week(JUICE, weeks_ago=n, kcal=1700) for n in (2, 1, 0)], **kw)


SENT = note.view(_brief())
AGAIN = note.view(_brief(last=STEP))
STILL = {"opening": "Water in place of the juice is not in the log yet, so here is a smaller step.",
         "main": {"title": "Water at 3 dinners", "do": "On 3 dinners, pour water in place of the juice.",
                  "when": GOOD["main"]["when"]},
         "keep": GOOD["keep"]}


def _errors(sent=SENT, base=GOOD, *, checks=None, **changes):
    answer = json.loads(json.dumps(base))
    for path, value in changes.items():
        part, _, key = path.partition("__")
        if key:
            answer[part][key] = value
        else:
            answer[part] = value
    return [f"{e.code}: {e.detail}" for e in note.check_note(answer, sent, **(checks or {}))]


def test_a_good_note_passes():
    assert "second" not in SENT  # one change is enough for this week
    assert _errors() == []
    assert _errors(AGAIN, STILL) == []


@pytest.mark.parametrize("changes, code", [
    ({"opening": "There are 15 juices this week."}, "number"),
    ({"opening": "You drank juice at every lunch."}, "wording"),
    ({"opening": "Unfortunately there is juice at every lunch."}, "wording"),
    ({"opening": "On Monday there was juice at lunch."}, "wording"),
    ({"opening": "Last week was the same: 14 juices."}, "direction"),
    ({"main__do": "Pour water at every dinner, with a yogurt after."}, "step"),
    ({"main__do": "Leave the juice out at every dinner and have some cheese."}, "name"),
    ({"main__when": "When you set the table, remember the water jug."}, "style"),
    ({"main__when": "At dinner, put the jug on the table."}, "schema"),
    ({"main__title": "Pour water in place of the juice at every single dinner"}, "schema"),
    ({"keep": "Fruit and vegetables are above the French advice."}, "number"),
    ({"main__do": "Pour water at every dinner in place of the juice, for more vitamins."}, "claim"),
    ({"keep": ""}, "schema"),
])
def test_what_is_refused(changes, code):
    assert any(e.startswith(code) for e in _errors(**changes)), _errors(**changes)


def test_number_words_are_checked_as_digits():
    answer = note.parse(json.dumps(GOOD).replace("14 this week", "Fourteen this week"), SENT)
    assert note.check_note(answer, SENT) == []
    wrong = note.parse(json.dumps(GOOD).replace("14 this week", "twelve this week"), SENT)
    assert note.check_note(wrong, SENT)[0].code == "number"
    assert note.check_note(note.parse("not json", SENT), SENT)[0].code == "schema"


def test_a_number_the_brief_gives_in_words_may_be_a_digit():
    sent = {**SENT, "win": {"about": "protein", "trend": "up two weeks in a row: 76 g, then 83 g, now 94 g a day"}}
    keep = "Protein is up 2 weeks in a row: 76 g, then 83 g, now 94 g a day."
    assert _errors(sent, keep=keep) == []


FRUIT = {"main": {"about": "fruit and vegetables", "this_week": "150 g a day, the least at dinner",
                  "step": "a fruit (apple) to finish dinner, on 4 days", "moment": "when you clear the plates after dinner"}}


@pytest.mark.parametrize("opening, fine", [
    ("Fruit and vegetables are at 150 g a day, the least at dinner.", True),
    ("Fruit at dinner on 4 days this week.", False),  # the plan, told as if it had happened
    ("There is an apple after dinner this week.", False),
    ("Fruit is low at dinner.", False),  # the number is there to be used
])
def test_the_opening_is_about_the_log_and_not_about_the_plan(opening, fine):
    answer = {"opening": opening, "main": {
        "title": "An apple after dinner", "do": "Finish dinner with an apple on 4 days.",
        "when": "When you clear the plates after dinner, bring the apple."}}
    assert (note.check_note(answer, FRUIT) == []) is fine


def test_what_goes_well_is_not_told_as_a_shortfall():
    sent = {**SENT, "win": {"about": "fish", "this_week": "3 meals", "last_week": "1 meal",
                            "french_advice": "2 meals a week", "compared": "above the French advice"}}
    assert any(e.startswith("direction") for e in _errors(sent, keep="Fish went from 1 to 3 meals, closer to the 2 advised."))


def test_a_sentence_with_an_unfounded_claim_is_dropped():
    answer = json.loads(json.dumps(GOOD))
    answer["main"]["do"] += " This adds variety and fibre."
    assert note.parse(json.dumps(answer), SENT) == GOOD
    answer["main"]["do"] = GOOD["main"]["do"].rstrip(".") + " to increase water intake."
    assert note.parse(json.dumps(answer), SENT) == GOOD
    for odd in ("[1]", '{"main": 3}', '{"main": {"do": null}}'):  # the checker refuses these
        assert note.check_note(note.parse(odd, SENT), SENT)[0].code == "schema"


def test_a_step_for_next_week_is_not_told_as_one_for_this_week():
    answer = json.loads(json.dumps(GOOD))
    answer["main"] |= {"title": "Water at dinner this week", "do": "Pour water at every dinner this week. It is already on 1 lunch this week."}
    assert note.parse(json.dumps(answer), SENT)["main"] | {"when": ""} == {
        "title": "Water at dinner", "do": "Pour water at every dinner. It is already on 1 lunch this week.", "when": ""}


def test_the_whole_step_must_arrive():
    assert any("3" in e for e in _errors(AGAIN, STILL, main__title="Water with dinner",
                                         main__do="Pour water in place of the juice."))


def test_one_more_meal_may_be_said_in_words():
    sent = {"main": {"about": "fish", "this_week": "no meal with fish", "moment": "when you write the shopping list",
                     "step": "salmon, sardines or mackerel, tinned is fine, at 1 more meal"}}
    answer = {"opening": "No meal with fish this week.",
              "main": {"title": "Fish once", "do": "Put sardines or mackerel, tinned is fine, on the table at one more meal.",
                       "when": "When you write the shopping list, add a tin of sardines."}}
    assert note.check_note(answer, sent) == []


def test_last_week_may_be_told_about_what_goes_well():
    sent = {**SENT, "win": {"about": "fish", "this_week": "3 meals", "last_week": "1 meal", "french_advice": "2 meals a week"}}
    assert _errors(sent, keep="Fish is at 3 meals, against 1 last week.") == []


def test_the_last_step_is_told_as_it_went():
    assert any("smaller" in e for e in _errors(AGAIN, STILL, opening="Water in place of the juice is not in the log yet."))
    assert any("not in the log yet" in e for e in _errors(AGAIN, STILL, opening="Here is a smaller step for the juice."))
    done = {**AGAIN, "last_step": {"step": "water", "result": "done", "now": "the next step",
                                   "numbers": "7 drinks, against 14 the week before"}}
    assert _errors(done, STILL, opening="Water with dinner worked: 7 drinks, against 14 the week before.") == []
    assert any("14" in e for e in _errors(done, STILL, opening="Water with dinner worked."))
    assert _errors(done, STILL, opening="Water halved the juices: 7 juices, against 14 the week before.") == []
    assert _errors(done, STILL, opening="Water with dinner cut drinks from 14 to 7 this week.") == []
    assert any("7 drinks" in e for e in _errors(done, STILL, opening="Water with dinner took the drinks from 7 to 14."))
    # 7 drinks are left; they are not 7 glasses of water.
    assert any("7 drinks" in e for e in _errors(done, STILL, opening="Water replaced the juice 7 times, against 14 the week before."))
    assert any("did happen" in e for e in _errors(done, STILL, opening="7 drinks against 14, not in the log yet."))


def test_shop_products_and_avoided_foods_are_refused():
    checks = {"shops": ["Zorvia", "High Protein", "Morning Cacaoté"]}
    assert any("Zorvia" in e for e in _errors(main__when="When you set the table, open the Zorvia.", checks=checks))
    assert any("High Protein" in e for e in _errors(main__when="When you set the table, open the High Protein.", checks=checks))
    # One everyday word of a product's name is not the product.
    assert _errors(main__when="When you set the table, fill the jug high.", checks=checks) == []
    wine = "When you set the table for dinner, move the wine away."
    assert any(e.startswith("food_rules") for e in _errors(main__when=wine, checks={"rules": Rules(no_alcohol=True)}))
    # A food that was logged may be talked about, whatever the rules say.
    ham = {**SENT, "main": {**SENT["main"], "step": "eggs in place of the ham"}}
    said = {"main__do": "Put eggs in place of the ham.", "checks": {"rules": Rules(no_pork=True), "logged": ["Ham, cooked"]}}
    assert _errors(ham, **said) == []


def test_only_the_asked_fields_and_the_fitting_instructions():
    fields = note.schema(SENT)["schema"]
    assert set(fields["required"]) == {"opening", "main", "keep"} == set(fields["properties"])
    text = note.instructions(SENT)
    assert "{" not in text.split("An example")[0] and "second" not in text and "last_step" not in text
    assert "smaller" in note.instructions(AGAIN)
    calm = {"win": SENT["win"]}
    assert "nothing" in note.instructions(calm).lower() and "main" not in note.instructions(calm)
    # About 4 characters a token: the live model allows 10,000 tokens a minute.
    assert len(note.instructions(AGAIN)) + len(json.dumps(AGAIN)) < 5000


@pytest.mark.parametrize("changes", [
    {"main__do": "Pour juice at every dinner in place of water."},
    {"main__do": "Swap the water for juice at every dinner."},
    {"main__do": "At every dinner, replace water with juice."},
    {"main__do": "At every dinner, juice takes over: have it instead of the water."},
    {"main__do": "Pour water and juice at every dinner."},
    {"main__do": "Do not pour water at every dinner in place of the juice."},
    {"main__do": "Pour water at every lunch in place of the juice."},
    {"main__do": "Pour water at every lunch in place of the juice; the one at dinner stays."},
    {"main__do": "Pour water at every dinner in place of the juice. Keep the juice at dinner."},
    {"main__do": "Pour water at dinner in place of the juice."},  # how often is part of the step
    {"main__do": "Pour water at breakfast and at every dinner in place of the juice."},
    {"main__title": "Juice with dinner"},
    {"main__when": "When you set the table for dinner, pour the juice."},
    {"main__when": "When you lay out breakfast, put the water jug on it."},
    {"keep": "Fruit and vegetables are at 400 g a day, above the 490 g of the French advice."},
    {"keep": "Fruit and vegetables are at 400 g a day, and the French advice is 490 g."},
    {"keep": "Fruit and vegetables are at 490 kg a day, above the 400 g of the French advice."},
    {"keep": "Fruit and vegetables are at 490 g a week, above the 400 g of the French advice."},
    {"keep": "Fruit and vegetables are at 490 g a day, less than the 400 g of the French advice."},
    {"opening": "There is juice at every breakfast and every dinner: 14 this week."},
])
def test_a_fact_turned_round_is_refused(changes):
    assert _errors(**changes) != []


def test_a_step_that_adds_or_halves_is_not_told_as_the_other():
    sent = {"main": {"about": "fish", "this_week": "no meal with fish", "moment": "when you write the shopping list",
                     "step": "salmon, sardines or mackerel, tinned is fine, at 1 more meal"}}
    answer = {"opening": "No meal with fish this week.", "main": {
        "title": "Fish once", "do": "Cut the salmon at 1 meal.", "when": "When you write the shopping list, add sardines."}}
    assert any("adds a food" in e.detail for e in note.check_note(answer, sent))
    sent["main"] |= {"about": "salt", "this_week": "soup brings the most salt, on 7 occasions",
                     "step": "half the usual amount of soup, 4 times"}
    answer = {"opening": "Soup brings the most salt, on 7 occasions.", "main": {
        "title": "Soup 4 times", "do": "Have more soup than the usual amount, 4 times.",
        "when": "When you write the shopping list, think of the soup."}}
    assert any("half" in e.detail for e in note.check_note(answer, sent))


def test_a_trend_and_last_week_keep_their_order():
    up = {**SENT, "win": {"about": "protein", "trend": "up two weeks in a row: 76 g, then 83 g, now 94 g a day"}}
    assert _errors(up, keep="Protein is up 2 weeks in a row: 76 g, then 83 g, now 94 g a day.") == []
    assert _errors(up, keep="Protein is up: 94 g, then 83 g, now 76 g a day.") != []
    fish = {**SENT, "win": {"about": "fish", "this_week": "3 meals", "last_week": "1 meal",
                            "french_advice": "2 meals a week", "compared": "above the French advice"}}
    assert _errors(fish, keep="Fish went from 1 to 3 meals, above the 2 of the French advice.") == []
    assert _errors(fish, keep="Fish went from 3 to 1 meals this week.") != []


RECORDED = json.loads((Path(__file__).parents[2] / "docs/evals/runs-2026-12-30/note-v10.json").read_text(encoding="utf-8"))


def _recorded(case):
    advice = [s for s in case["out"] if s["kind"] != "keep_going"]
    answer = {"opening": case["out"][0]["opening"]}
    for part, s in zip([p for p in ("main", "second") if p in case["sent"]], advice, strict=True):
        answer[part] = {"title": s["title"], "do": s["body"], **({"when": s["when"]} if part == "main" else {})}
    if "win" in case["sent"]:
        answer["keep"] = case["out"][-1]["body"]
    return answer


@pytest.mark.parametrize("case", RECORDED, ids=lambda c: c["name"])
def test_what_the_real_model_wrote_still_passes_and_so_do_the_apps_own_words(case):
    answer, sent = _recorded(case), case["sent"]
    assert note.check_note(answer, sent) == []
    assert note.check_note(note.in_plain_words(answer, sent), sent) == []


def test_the_apps_own_words_put_a_wrong_answer_right():
    wrong = json.loads(json.dumps(GOOD))
    wrong["main"]["do"] = "Pour juice at every dinner in place of water."
    wrong["keep"] = "Fruit and vegetables are at 400 g a day, above the 490 g of the French advice."
    said = note.in_plain_words(wrong, SENT)
    assert note.check_note(said, SENT) == []
    assert said["main"]["do"].startswith("Water, still or sparkling") and "in place of the juice" in said["main"]["do"]
    assert said["keep"] == "Fruit and vegetables: 490 g a day. The French advice is 400 g a day."
    assert note.in_plain_words(None, SENT) is None


def test_advice_is_shown_only_under_the_rules_and_the_goal_it_was_written_for():
    sheet = {"rules": note.rules_of(Rules(halal=True, allergens=frozenset({"nuts"}))), "goal": {"type": "maintain"}}
    fits = lambda rules, goal="maintain": note.still_fits(sheet, rules, goal)
    assert fits(Rules(halal=True, allergens=frozenset({"nuts"}))) and fits(Rules())  # a rule taken away is harmless
    assert not fits(Rules(halal=True, allergens=frozenset({"nuts", "milk"}))) and not fits(Rules(no_pork=True))
    assert not fits(Rules(), "lose")
    assert note.still_fits({}, Rules(), None) and not note.still_fits({}, Rules(no_alcohol=True), None)


def test_what_is_stored_can_be_followed_up():
    brief = _brief()
    main, keep = note.as_suggestions(GOOD, brief, {})
    assert main["opening"] == GOOD["opening"] and main["body"] == GOOD["main"]["do"]
    assert main["why"] == brief["main"]["why"] and main["sources"][0]["url"].startswith("https://www.mangerbouger.fr")
    assert keep["kind"] == "keep_going" and keep["body"] == GOOD["keep"]
    again = choose([week(JUICE, weeks_ago=n) for n in (2, 1, 0)], last=main["step"])
    assert again["last"]["result"] == "not_yet" and again["main"]["days"] == 3
