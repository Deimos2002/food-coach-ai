from datetime import date, timedelta
from decimal import Decimal as D

from app.domain.day_status import DayEvent, DayStatus, next_status
from app.domain.targets import Profile, Targets, compute_targets
from app.domain.weights import WeightEntry, compute_trend


def entries(*weights):
    return [WeightEntry(date(2026, 10, 1) + timedelta(days=i), D(w)) for i, w in enumerate(weights)]


def test_a19_typo_first_entry_does_not_poison_trend():
    result = compute_trend(entries("7.5", "72.1", "72.3", "72.0", "72.2", "72.4"))
    assert all(not point.flagged for point in result[1:])
    assert D("72.0") <= result[-1].trend <= D("72.4")


def test_outlier_flagged_after_five():
    result = compute_trend(entries("72", "72", "72", "72", "72", "75.5"))
    assert result[-1].flagged
    assert result[-1].trend == D("72.00")


def test_two_flagged_same_side_suggest_confirm():
    result = compute_trend(entries("72", "72", "72", "72", "72", "75.5", "75.6"))
    assert not result[-2].suggest_confirm
    assert result[-1].flagged
    assert result[-1].suggest_confirm


def profile(pace="0.5"):
    return Profile("male", 1996, D(180), D("1.55"), "lose", D(pace))


def test_targets_male_example():
    assert compute_targets(profile(), D(80), date(2026, 10, 12)) == Targets(2759, 2319, 144)


def test_pace_capped_at_1pct():
    assert compute_targets(profile("2"), D(80), date(2026, 10, 12)) == compute_targets(
        profile("1"), D(80), date(2026, 10, 12)
    )


TODAY = date(2026, 12, 30)


def _targets(birth_year, height, kg, *, sex="female", goal="lose", pace="1", activity="1.2", learned=None):
    return compute_targets(Profile(sex, birth_year, D(height), D(activity), goal, D(pace)), D(kg), TODAY, learned)


def test_no_target_for_a_child():
    for goal in ("lose", "maintain", "gain"):
        t = _targets(2016, "135", "30", goal=goal)
        assert (t.kcal, t.maintenance_kcal, t.protein_g) == (None, None, None) and "adults" in t.withheld


def test_the_year_of_the_18th_birthday_is_not_yet_adult():
    assert _targets(2008, "165", "60", goal="maintain").kcal is None
    assert _targets(2007, "165", "60", goal="maintain").kcal is not None


def test_no_weight_loss_for_someone_light_or_when_it_would_take_too_little_food():
    older = _targets(1956, "150", "45")  # was 789 kcal
    assert older.kcal is None and older.maintenance_kcal == 1052 and "already low" in older.withheld
    assert "less than 1200 kcal" in _targets(1950, "148", "52").withheld
    assert _targets(1990, "170", "57").kcal is None  # a body mass index of 19.7
    assert _targets(1990, "170", "57", goal="maintain").kcal is not None


def test_a_target_never_goes_under_the_least_the_app_suggests():
    slow = _targets(1996, "165", "60")  # 25% under 1,568 would be 1,176
    assert (slow.kcal, slow.floor, slow.withheld) == (1200, True, None)
    assert _targets(1985, "175", "70", sex="male").kcal == 1500
    # The user's own learned figure is held to the same limits.
    assert _targets(1996, "165", "60", learned=D(1150)).kcal is None
    assert _targets(1996, "165", "60", learned=D(980), goal="maintain").kcal is None


def test_a_weight_typed_wrong_gives_no_target():
    for kg in ("7.5", "390"):
        t = _targets(1996, "172", kg, goal="maintain")
        assert t.kcal is None and "do not fit together" in t.withheld


def test_a17_delete_from_complete_becomes_partial():
    assert next_status(DayStatus.COMPLETE, DayEvent.ITEM_DELETED) == DayStatus.PARTIAL


def test_add_to_complete_stays_complete():
    assert next_status(DayStatus.COMPLETE, DayEvent.ITEM_ADDED) == DayStatus.COMPLETE
