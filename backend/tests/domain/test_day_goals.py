from decimal import Decimal

from app.domain.day_goals import evaluate_day
from app.domain.day_state import DayItem
from app.domain.item_calc import ItemNutrient
from app.domain.values import Nutrient as N
from app.domain.values import Qualifier, Range

D = Decimal
ZERO = Range.point(D(0))


def item(unresolved=(), **values):
    """An item whose nutrients are points, ranges, "trace" or None (unknown)."""
    out = {}
    for n in N:
        v = values.get(n.value, 0)
        if v is None:
            out[n] = ItemNutrient(False, None, Qualifier.NONE)
        elif v == "trace":
            out[n] = ItemNutrient(True, Range(D(0), None), Qualifier.TRACE)
        else:
            low, high = v if isinstance(v, tuple) else (v, v)
            out[n] = ItemNutrient(True, Range(D(str(low)), D(str(high))), Qualifier.NONE)
    return DayItem("x", out, frozenset(unresolved))


def goals(items, fruit_veg=ZERO, kcal=2170, protein=122):
    return evaluate_day(items, fruit_veg, kcal, protein)


def line(key, items, **kw):
    return next(x for x in goals(items, **kw).lines if x.key == key)


def test_the_six_goals_and_their_figures():
    lines = goals([item()]).lines
    assert [(x.key, x.kind, x.target) for x in lines] == [
        ("fruit_veg", "reach", 400), ("fibre", "reach", 30), ("protein", "reach", 122),
        ("sugars", "limit", 100), ("saturated_fat", "limit", 29), ("salt", "limit", 5)]


def test_what_is_left_adds_up_with_what_is_shown():
    fibre = line("fibre", [item(fibre=16.4)])
    assert (fibre.lower, fibre.left, fibre.status, fibre.sure) == (16, 14, "open", True)
    salt = line("salt", [item(salt=0.74)])
    assert (salt.lower, salt.left) == (D("0.7"), D("4.3"))


def test_reached_and_over_come_from_what_the_log_proves():
    assert line("fibre", [item(fibre=(28, 40))]).status == "open"
    assert line("fibre", [item(fibre=31)]).status == "met"
    assert line("fibre", [item(fibre=31)]).left == 0
    assert line("salt", [item(salt=(4, 7))]).status == "open"
    assert line("salt", [item(salt=5.2)]).status == "over"
    assert line("salt", [item(salt=2)]).status == "open"


def test_an_unknown_value_makes_the_gap_unsure_not_zero():
    fibre = line("fibre", [item(fibre=16), item(fibre=None)])
    assert (fibre.lower, fibre.upper, fibre.sure) == (16, None, False)
    # Cooking additions nobody declared: the salt known so far is a minimum.
    assert line("salt", [item(salt=1, unresolved=[N.SALT])]).sure is False


def test_a_trace_is_too_little_to_make_a_goal_unsure():
    fibre = line("fibre", [item(fibre=16), item(fibre="trace")])
    assert (fibre.upper, fibre.sure) == (16, True)


def test_a_wide_range_is_unsure_and_a_narrow_one_is_not():
    assert line("fruit_veg", [], fruit_veg=Range(D(270), D(300))).sure is True
    assert line("fruit_veg", [], fruit_veg=Range(D(270), D(390))).sure is False
    assert line("fruit_veg", [], fruit_veg=Range(D(270), None)).sure is False


def test_without_a_profile_the_two_goals_that_need_one_have_no_target():
    got = {x.key: (x.target, x.left, x.status) for x in goals([item(protein=50)], kcal=None, protein=None).lines}
    assert got["protein"] == (None, None, "open")
    assert got["saturated_fat"] == (None, None, "open")
    assert got["fibre"][0] == 30


def test_energy_is_the_middle_of_its_range_in_tens():
    energy = goals([item(energy_kcal=(1040, 1094))]).energy
    assert (energy.eaten, energy.target, energy.left, energy.sure) == (1070, 2170, 1100, True)
    assert goals([item(energy_kcal=2400)]).energy.left == 0
    unknown = goals([item(energy_kcal=500), item(energy_kcal=None)]).energy
    assert (unknown.eaten, unknown.sure) == (500, False)
    assert goals([item(energy_kcal=500)], kcal=None, protein=None).energy.left is None


def test_a_value_without_an_upper_end_stays_open_unless_it_is_a_trace():
    label = item()
    label = DayItem("x", {**label.nutrients, N.SALT: ItemNutrient(True, Range(D(1), None), Qualifier.NONE)})
    salt = line("salt", [label])
    assert (salt.lower, salt.upper, salt.sure, salt.status) == (D("1.0"), None, False, "open")
    assert line("salt", [item(salt="trace")]).sure


def test_a_minor_sees_amounts_without_adult_goals():
    lines = evaluate_day([item(sugars=120)], ZERO, None, None, adult=False).lines
    assert all(x.target is None and x.status == "open" for x in lines)
    assert next(x for x in lines if x.key == "sugars").lower == 120
