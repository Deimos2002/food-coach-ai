import random
from datetime import date, timedelta
from decimal import Decimal

from app.domain.energy_learned import learn, window

D = Decimal
MON = date(2026, 11, 2)


def days(n):
    return [MON + timedelta(days=i) for i in range(n)]


def test_window_is_the_four_full_weeks_before_this_one():
    for d in days(7):  # the same all week long
        assert window(d) == (MON - timedelta(days=28), MON - timedelta(days=1))


def test_too_little_data_keeps_the_formula():
    intake = {d: D(2000) for d in days(9)}
    weights = [(d, D(80)) for d in days(28)]
    got = learn(D(2500), D(1700), intake, weights)
    assert (got.used, got.maintenance) == (False, 2500)
    # Six weigh-ins in one week say nothing about a trend.
    assert not learn(D(2500), D(1700), {d: D(2000) for d in days(20)}, weights[:7]).used


def test_steady_weight_means_intake_is_maintenance():
    got = learn(D(2600), D(1700), {d: D(2100) for d in days(28)}, [(d, D(80)) for d in days(28)])
    assert got.used
    assert 2100 <= got.maintenance <= 2140  # most of the way from 2600 to 2100


def test_losing_weight_means_maintenance_is_above_intake():
    # 0.5 kg a week is 550 kcal a day.
    weights = [(d, D(80) - D(i) / 14) for i, d in enumerate(days(28))]
    got = learn(D(2200), D(1700), {d: D(2000) for d in days(28)}, weights)
    assert 2510 <= got.maintenance <= 2550


def test_little_data_moves_the_target_less():
    weights = [(d, D(80)) for d in days(28)]
    month = learn(D(2600), D(1700), {d: D(2100) for d in days(28)}, weights)
    sparse = learn(D(2600), D(1700), {d: D(2100) for d in days(28)[::2]}, weights[::4])
    assert month.maintenance < sparse.maintenance < 2600
    assert sparse.sd > month.sd


def test_result_stays_humanly_possible():
    weights = [(d, D(80)) for d in days(28)]
    got = learn(D(2500), D(1700), {d: D(300) for d in days(28)}, weights)
    assert got.maintenance == D(1700) * D("1.2")


def simulate(people=300, seed=7):
    """Synthetic people, not users: true maintenance is off from the formula by 400 kcal (one
    deviation), they log 4 days in 5, weigh in every other day with 0.6 kg of noise, eat 300
    kcal more or less from day to day and log 0-20% too little."""
    rng = random.Random(seed)
    formula_error, learned_error = [], []
    for _ in range(people):
        formula = rng.gauss(2400, 250)
        truth = formula + rng.gauss(0, 400)
        plan = truth - rng.uniform(0, 500)
        under = rng.uniform(0, 0.2)
        kg, water, intake, weights = rng.uniform(60, 100), 0.0, {}, []
        for i, d in enumerate(days(28)):
            eaten = rng.gauss(plan, 300)
            kg += (eaten - truth) / 7700
            water = 0.5 * water + rng.gauss(0, 0.5)  # today's water is partly yesterday's
            if rng.random() < 0.8:
                intake[d] = D(round(eaten * (1 - under)))
            if i % 2 == 0:
                weights.append((d, D(str(round(kg + water, 1)))))
        got = learn(D(round(formula)), D(round(formula / 1.5)), intake, weights)
        # What keeps this person's weight stable, as they would log it.
        on_their_scale = truth - under * plan
        formula_error.append(abs(formula - on_their_scale))
        learned_error.append(abs(float(got.maintenance) - on_their_scale))
    return sorted(formula_error), sorted(learned_error)


def test_learned_beats_the_formula_on_simulated_people():
    formula, learned = simulate()
    n = len(formula)

    def within(errors, kcal):
        return sum(e <= kcal for e in errors) / n

    assert learned[n // 2] < formula[n // 2] * 0.6
    assert within(learned, 250) > within(formula, 250) + 0.25
