from decimal import Decimal

from app.domain.changes import change


def days(*grams):
    return [Decimal(str(g)) for g in grams]


LOW = days(16, 18, 17, 19, 15, 17, 18)


def test_a_clear_move_is_named():
    assert change(LOW, days(24, 26, 25, 27, 23, 25, 24)) == "up"
    assert change(days(24, 26, 25, 27, 23, 25, 24), LOW) == "down"


def test_ordinary_ups_and_downs_are_not_a_change():
    assert change(days(10, 30, 15, 25, 12, 28), days(14, 34, 16, 26, 15, 30)) == "unclear"
    # Certain, but too small to matter.
    assert change(days(20, 20, 20, 20, 20, 20), days(21, 21, 21, 21, 21, 21)) == "unclear"
    assert change(days(0, 0, 0, 0, 0, 0), days(0, 0, 0, 0, 0, 0)) == "unclear"


def test_too_few_days_say_nothing():
    assert change(LOW, days(40, 41, 42, 40, 41)) is None
    assert change([], []) is None
