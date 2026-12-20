from dataclasses import replace

import numpy as np
import pytest

from mmrl.benchmarks import (
    QuoteMDP,
    compare_distributions,
    evaluate_quote_policy,
    learn_quote_mdp,
    pareto_front,
    sequence_statistics,
    solve_quote_mdp,
)
from mmrl.control import choose_hedge, joint_quote_hedge
from mmrl.forecasting import FittedModel, Forecasts
from mmrl.numerics import InferenceLayout, compare_decisions, run_numerics


def test_known_optimum_matches_one_step_independent_expected_spread_income():
    m = QuoteMDP(horizon=1, limit=2, running_risk=0, terminal_risk=0)
    value, policy = solve_quote_mdp(m)
    expected = 2 * max(m.arrival * np.exp(-m.decay * d) * (d - m.fee) for d in [0, 1, 2])
    assert value[0, m.limit] == pytest.approx(expected)
    assert evaluate_quote_policy(m, policy) == pytest.approx(expected)
    zero = QuoteMDP(arrival=0)
    value, policy = solve_quote_mdp(zero)
    for q in range(-zero.limit, zero.limit + 1):
        assert value[0, q + zero.limit] == pytest.approx(
            -zero.horizon * zero.running_risk * q * q - zero.terminal_risk * q * q
        )
    with pytest.raises(ValueError):
        evaluate_quote_policy(m, np.zeros((2, 2, 2), dtype=np.int64))


def test_q_learning_uses_training_oracle_and_converges_toward_exact_control():
    m = QuoteMDP(horizon=3, limit=1)
    result = learn_quote_mdp(m, 30000, 17)
    assert -1e-12 <= result["exact_regret"] < 0.15
    a, b = learn_quote_mdp(m, 100, 2), learn_quote_mdp(m, 100, 2)
    assert a == b
    for updates, seed in [(0, 1), (10, -1)]:
        with pytest.raises(ValueError):
            learn_quote_mdp(m, updates, seed)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"horizon": 0},
        {"limit": 0},
        {"arrival": 2},
        {"decay": -1},
        {"terminal_risk": -1},
    ],
)
def test_controlled_model_rejects_bad_probabilities_and_units(kwargs):
    with pytest.raises(ValueError):
        QuoteMDP(**kwargs)


def test_controlled_transition_mass_and_inventory_bounds():
    m = QuoteMDP()
    for q in range(-m.limit, m.limit + 1):
        for action in m.actions(q):
            outcomes = m.outcomes(q, action)
            assert sum(p for p, _, _ in outcomes) == pytest.approx(1)
            assert all(-m.limit <= nxt <= m.limit for p, nxt, _ in outcomes if p > 0)
    with pytest.raises(ValueError):
        m.outcomes(m.limit, (1, 1))


def test_distribution_statistics_and_unequal_sample_wasserstein():
    assert sequence_statistics([])["count"] == 0
    assert sequence_statistics([1, 1, 1])["lag1"] == 0
    assert sequence_statistics([1, 2, 3])["lag1"] == pytest.approx(1)
    assert compare_distributions([0, 2], [1])["wasserstein"] == 1
    assert compare_distributions([1], [1, 1])["wasserstein"] == 0
    for operation in [
        lambda: compare_distributions([], [1]),
        lambda: sequence_statistics([float("nan")]),
        lambda: sequence_statistics([[1]]),
    ]:
        with pytest.raises(ValueError):
            operation()


def test_joint_quote_action_value_and_impact_hedge_match_independent_grid():
    choice = joint_quote_hedge(100, 0, 0, 1, 0, 1, 0, 0, 0, 1, 2, 1)
    assert (choice.bid, choice.ask, choice.bid_size, choice.ask_size) == (98, 102, 1, 1)
    assert choice.value == pytest.approx(4 * np.exp(-1.2))
    args = dict(
        inventory=5,
        hedge=0,
        covariance=0.8,
        hedge_variance=1,
        cost=0.1,
        risk_weight=1,
        limit=5,
        impact=0.5,
    )
    hedge = choose_hedge(**args)
    expected = min(
        range(-5, 6), key=lambda u: (0.1 * abs(u) + 0.5 * u * u / 2 + (u * u + 8 * u) / 2, abs(u))
    )
    assert hedge == expected
    with pytest.raises(ValueError):
        joint_quote_hedge(100, 0, 0, 1, 2, 1, 0, 0, 0, 1, 2, 1)
    with pytest.raises(ValueError):
        joint_quote_hedge(100, 4, 0, 1, 0, 1, 0, 0, 0, 1, 2, 1)
    with pytest.raises(ValueError):
        choose_hedge(1, 0, 1, 1, 0, 1, 2, impact=-1)


def tiny_forecasts():
    fill = FittedModel(
        np.zeros(7), np.ones(7), np.array([0, 0, 0, 0, -1, 0, 0, 0], float), True, 1, 10, 0.1
    )
    price = replace(fill, coefficients=np.zeros(8), logistic=False)
    return Forecasts(fill, price)


def test_actual_float32_threshold_rounding_and_row_layouts():
    model = FittedModel(np.array([0.0]), np.array([1.0]), np.array([0.0, 1.0]), False, 1, 10, 0.1)
    assert model.predict([1 + 1e-8])[0] > 1
    low = replace(model, precision="float32")
    assert low.predict([1 + 1e-8])[0] == 1
    assert FittedModel.restore(low.record()).precision == "float32"
    with pytest.raises(ValueError):
        replace(model, precision="float16")
    models = tiny_forecasts()
    x = np.arange(21, dtype=float).reshape(3, 7) / 10
    for mode in ["batch", "batch_repeat", "scalar", "reversed", "float32"]:
        adapter = InferenceLayout(models, mode)
        np.testing.assert_allclose(
            adapter.predict_actions(x), models.predict_actions(x), rtol=1e-6, atol=1e-7
        )
        assert adapter.horizon_seconds == models.horizon_seconds
    with pytest.raises(ValueError):
        InferenceLayout(models, "bad")


def test_numerical_audit_counts_quotes_and_checks_paths():
    report = run_numerics(tiny_forecasts(), 30, (960000,))
    assert len(report["rows"]) == 5
    repeat = report["rows"][1]
    assert repeat["changed"] == 0 and repeat["fill_path_equal"] and repeat["order_path_equal"]
    assert report["boundary_example"]["float64_trade"] is True
    assert report["boundary_example"]["float32_trade"] is False
    assert compare_decisions({(1, "A"): (1,)}, {})["changed"] == 1
    for steps, seeds in [(0, (1,)), (20, ()), (20, (1, 1))]:
        with pytest.raises(ValueError):
            run_numerics(tiny_forecasts(), steps, seeds)


def test_pareto_front_retains_tradeoffs_and_removes_only_dominated_points():
    assert pareto_front([(1.0, 1.0), (2.0, 0.0), (0.5, 0.5), (1.0, 1.0)]) == [0, 1, 3]
    for points in [[], [(1.0,), (1.0, 2.0)], [(float("nan"),)]]:
        with pytest.raises(ValueError):
            pareto_front(points)
