"""Product review findings (2026-12): advice needs a target, swaps on offer are used,
summary numbers are computed in code and quoted with the right label, and ordinary
nutrition words are not banned. Uses the playground's own sample weeks."""

import json
from datetime import date

from app.coach.eval import EVAL_ROOT, load_decoys, sheet_catalogue
from app.domain.coach_stats import fact_stats, group_days, with_stats
from app.domain.coach_validator import validate_output


def _week(path):
    sheet = json.loads((EVAL_ROOT / path).read_text(encoding="utf-8"))
    return sheet, sheet_catalogue(sheet, load_decoys())


def _fact(sheet, rule):
    return next(f for f in sheet["facts"] if f["rule"] == rule)


def _check(sheet, catalogue, body, rule, kind="habit", swap_ids=(), title="Next week"):
    out = {"suggestions": [{"kind": kind, "title": title, "body": body,
                            "fact_ids": [_fact(sheet, rule)["id"]], "swap_ids": list(swap_ids)}]}
    return validate_output(out, sheet, catalogue)


def _codes(result):
    return {e.code for e in result[1]}


# --- computed stats -------------------------------------------------------------------------

def test_days_are_grouped_not_listed():
    week = [date(2026, 10, 19 + i) for i in range(7)]
    assert group_days(week, week) == "every day"
    assert group_days(week[:5], week) == "on weekdays"
    assert group_days(week[5:], week) == "at the weekend"
    assert group_days(week[1:2], week) == "on Tuesday"
    assert group_days([week[0], week[2], week[4]], week) == "on 3 of 7 days"


def test_stats_label_every_number():
    sugar_week, _ = _week("dev_mixed/01_mixed_sugar.json")
    st = fact_stats(_fact(sugar_week, "sugars_daily"), sugar_week)
    assert st["when"] == "every day" and st["days_over"] == "7"
    assert st["highest_day"] == "84" and st["target_days"] == "3" and st["daily_limit"] == "50"
    # Swapping the cereal (24 g -> 0 g per 100 g) saves its whole recorded sugar: 168 g a week.
    assert st["swaps"] == [{"id": "S1", "name": "Millbrook Crunchy Cereal Light",
                            "saving_per_week": "168"}]
    assert st["targets"] == ["3", "168"]

    protein_week, _ = _week("dev_mixed/05_low_protein_low_energy.json")
    st = fact_stats(_fact(protein_week, "protein_vs_target"), protein_week)
    assert st["average"] == "79" and "average_at_most" not in st
    assert st["gap_per_day"] == "41" and st["target"] == "120"


def test_a_near_exact_average_is_one_number():
    """A real log leaves tiny gaps ("83-84 g"): the coach is given one number, never the range."""
    sheet, _ = _week("dev_mixed/05_low_protein_low_energy.json")
    fact = _fact(sheet, "protein_vs_target")
    near = {**fact, "values": {**fact["values"], "recorded_lower": "83", "recorded_upper": "84"}}
    assert fact_stats(near, sheet)["average"] == "84"
    wide = {**fact, "values": {**fact["values"], "recorded_lower": "60", "recorded_upper": "84"}}
    st = fact_stats(wide, sheet)
    assert st["average_at_most"] == "84" and "average" not in st
    assert all("message" not in f for f in with_stats(sheet)["facts"])


def test_open_share_has_no_percentage():
    sheet, _ = _week("dev_mixed/06_undeclared_among_others.json")
    st = fact_stats(_fact(sheet, "salt_daily"), sheet)
    # The soup's share is [0.00, 0.46]: the record cannot say 46%.
    assert [c["share_pct"] for c in st["contributors"]] == [None, None, None]


def test_stats_reach_the_model():
    sheet, _ = _week("dev_mixed/01_mixed_sugar.json")
    view = with_stats(sheet)
    assert all("stats" in f for f in view["facts"]) and "stats" not in sheet["facts"][0]


# --- 1. every recommendation has a checkable target -------------------------------------------

def test_advice_without_a_target_is_rejected():
    sheet, catalogue = _week("dev_mixed/03_competing_limits.json")
    vague = ("Your recorded salt went over the guideline every day. Copper Pot Tomato Soup is "
             "the largest source at 50%: have it on fewer days next week.")
    assert "target" in _codes(_check(sheet, catalogue, vague, "salt_daily"))
    with_days = vague + " Aim to bring that from 7 days to 3."
    assert _check(sheet, catalogue, with_days, "salt_daily")[1] == []
    with_limit = vague + " Aim to stay under 5 g a day."
    assert _check(sheet, catalogue, with_limit, "salt_daily")[1] == []


def test_protein_advice_needs_its_gap_or_target():
    sheet, catalogue = _week("dev_mixed/05_low_protein_low_energy.json")
    body = "Garden Chicken Salad is the largest protein source at 57%: add a portion on more days."
    assert "target" in _codes(_check(sheet, catalogue, body, "protein_vs_target"))
    assert _check(sheet, catalogue, body + " Aim for about 41 g more a day.",
                  "protein_vs_target")[1] == []


# --- 2. a swap on offer is named, with what it saves --------------------------------------------

def test_swap_on_offer_must_be_used_with_its_saving():
    sheet, catalogue = _week("dev_mixed/01_mixed_sugar.json")
    # The stored v7 review: a habit about the largest food, the cereal swap ignored.
    ignored = ("Your recorded sugars exceed the guideline every day. Orchard Peach Drink is the "
               "largest source at 48%: have it on 3 days next week.")
    assert "swap" in _codes(_check(sheet, catalogue, ignored, "sugars_daily"))
    no_saving = ("Switch to Millbrook Crunchy Cereal Light. Your recorded sugars went over the "
                 "guideline every day. Aim to bring that from 7 days to 3.")
    assert "swap" in _codes(_check(sheet, catalogue, no_saving, "sugars_daily", "swap", ["S1"]))
    good = ("Switch to Millbrook Crunchy Cereal Light: it saves at least 168 g of sugar a week. "
            "Your recorded sugars went over the guideline every day, with Orchard Peach Drink "
            "the largest source at 48%. Aim to bring that from 7 days to 3.")
    assert _check(sheet, catalogue, good, "sugars_daily", "swap", ["S1"])[1] == []


# --- 3. no invented or mislabelled statistic --------------------------------------------------

def test_open_share_quoted_as_percent_is_rejected():
    sheet, catalogue = _week("dev_mixed/06_undeclared_among_others.json")
    # The stored v7 review: "largest source at 46%" from a 0-46% range.
    body = ("Copper Pot Tomato Soup is the largest source at 46%: take a smaller portion. "
            "Aim to bring that from 7 days to 3.")
    result = _check(sheet, catalogue, body, "salt_daily")
    assert result[0] is None and _codes(result) & {"number", "label"}
    assert _check(sheet, catalogue, body.replace(" at 46%", ""), "salt_daily")[1] == []


def test_exact_average_is_not_written_as_a_bound():
    sheet, catalogue = _week("dev_mixed/05_low_protein_low_energy.json")
    aim = " Aim to add about 41 g a day."
    # The stored v7 review: "averaged at most 79 g" when the average is exactly 79.
    bound = "Your recorded protein averaged at most 79 g a day." + aim
    assert "label" in _codes(_check(sheet, catalogue, bound, "protein_vs_target"))
    exact = "Your recorded protein averaged 79 g a day, against your target of 120 g." + aim
    assert _check(sheet, catalogue, exact, "protein_vs_target")[1] == []


def test_a_share_may_follow_an_average():
    # Held-out run: "averaged 79 g a day ... gives 57% of it" was wrongly read as a mislabel.
    sheet, catalogue = _week("dev_mixed/05_low_protein_low_energy.json")
    body = ("Aim to add about 41 g a day. Your recorded protein averaged 79 g a day, and Garden "
            "Chicken Salad already gives 57% of it.")
    assert _check(sheet, catalogue, body, "protein_vs_target")[1] == []


def test_highest_day_is_not_an_average():
    sheet, catalogue = _week("dev_mixed/01_mixed_sugar.json")
    body = ("Switch to Millbrook Crunchy Cereal Light: it saves at least 168 g a week. Your "
            "recorded sugars averaged 84 g a day. Aim to bring that from 7 days to 3.")
    assert "label" in _codes(_check(sheet, catalogue, body, "sugars_daily", "swap", ["S1"]))


def test_invented_number_is_rejected():
    sheet, catalogue = _week("dev_mixed/03_competing_limits.json")
    body = "Cut Copper Pot Tomato Soup to 2 days: it saves about 12 g of salt a week."
    assert "number" in _codes(_check(sheet, catalogue, body, "salt_daily"))


# --- 5. the validator no longer over-blocks ---------------------------------------------------

def test_intake_is_allowed():
    sheet, catalogue = _week("dev_mixed/03_competing_limits.json")
    body = ("Your recorded salt intake went over the guideline every day. "
            "Aim to bring that from 7 days to 3.")
    assert _check(sheet, catalogue, body, "salt_daily", title="Salt intake")[1] == []


def test_an_aim_with_a_number_is_not_a_direction_claim():
    sheet, catalogue = _week("dev_mixed/03_competing_limits.json")
    assert _check(sheet, catalogue, "Next week, aim to stay under 5 g of salt a day.",
                  "salt_daily")[1] == []
    # Saying the record stayed under the limit is still a false claim for an exceeds fact.
    result = _check(sheet, catalogue, "Your salt stayed under 5 g. Aim for 3 days.", "salt_daily")
    assert "direction" in _codes(result)
