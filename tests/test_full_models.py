from dataclasses import replace
from fractions import Fraction
from itertools import product

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from mmrl.accounting import FuturesAccount
from mmrl.control import OptimalQuoter, choose_hedge, expected_queue_fill, keep_order_value
from mmrl.core import Fill, Instrument, Side, Snapshot
from mmrl.forecasting import CausalFeatures, Forecasts, fit_fill_intensity, fit_model
from mmrl.markets import generate_path
from mmrl.models import inventory_hjb
from mmrl.portfolio import (
    PortfolioAction,
    allocate_actions,
    interval_factor_risk,
    net_hedge_targets,
)
from mmrl.program import capacity_study, compare, exit_study, recovery_study, shared_hedge_study
from mmrl.research_models import (
    ExitRiskModel,
    evaluate_capacity,
    fit_recovery,
    solve_capacity,
    typed_decision,
)
from mmrl.risk import Reservation, RiskBook
from mmrl.simulation import Config, Simulation
from mmrl.training import calibrate


@pytest.fixture(scope="module")
def calibration():
    return calibrate((10, 11), 250)


def test_training_cutoffs_scaling_and_serialisation():
    x = np.arange(40, dtype=float).reshape(20, 2)
    y = 2 + 3 * x[:, 0]
    model = fit_model(x, y, np.arange(20), np.arange(20) + 1, 30, ridge=0.001)
    np.testing.assert_allclose(model.predict(x), y, atol=0.01)
    assert model.record()["cutoff"] == 30
    probability = fit_model(
        x, (x[:, 0] > 20).astype(int), np.arange(20), np.arange(20) + 1, 30, logistic=True
    )
    assert probability.predict(x[0])[0] < probability.predict(x[-1])[0]
    forecasts = Forecasts(probability, model, (model,), (probability, probability))
    assert forecasts.fill_uncertainty(x[0]) == 0
    assert forecasts.estimate(x[0])[2] == 0
    assert forecasts.record()["fill_ensemble"]
    assert Forecasts(probability, model).fill_uncertainty(x[0]) == 0
    for args in [
        (x, y, np.arange(20), np.arange(20) + 1, 20),
        (x, y, np.arange(20), np.arange(20) - 1, 30),
        (x, y[:-1], np.arange(20), np.arange(20), 30),
    ]:
        with pytest.raises(ValueError):
            fit_model(*args)
    for kwargs in [{"ridge": 0}, {"logistic": True}]:
        with pytest.raises(ValueError):
            fit_model(x, y, np.arange(20), np.arange(20), 30, **kwargs)
    with pytest.raises(ValueError):
        model.predict([[np.nan, 1]])
    with pytest.raises(ValueError):
        model.predict([1, 2, 3])


def test_causal_features_ignore_reordered_snapshots():
    state = CausalFeatures()
    first = Snapshot("A", 0, ((99, 10),), ((101, 10),))
    assert state.update(first, 0)
    next_book = replace(first, timestamp=1_000_000, bids=((100, 10),), asks=((102, 10),))
    state.update(next_book, 2_000_000)
    assert state.variance_rate > 0
    assert not state.update(first, 3_000_000)
    assert state.last == next_book
    assert len(state.vector(1, 1, 5, 4_000_000)) == 7
    with pytest.raises(ValueError):
        state.update(next_book, 0)
    with pytest.raises(ValueError):
        CausalFeatures().vector(1, 1, 1, 0)


def test_poisson_queue_against_explicit_distribution():
    import math

    mean = 2.5
    expected = sum(
        min(3, max(0, n - 2)) * math.exp(-mean) * mean**n / math.factorial(n) for n in range(40)
    )
    assert expected_queue_fill(2, 3, 5, 0.5) == pytest.approx(expected)
    assert expected_queue_fill(100, 2, 1, 0.1) < expected_queue_fill(0, 2, 1, 0.1)
    assert expected_queue_fill(0, 0, 1, 1) == 0
    assert keep_order_value(0, 2, 3, 1, 2, 0, 1, 0.5) < keep_order_value(0, 2, 3, 1, 2, 0, 0, 0.5)
    for call in [
        lambda: expected_queue_fill(-1, 1, 1, 1),
        lambda: keep_order_value(1, 1, 1, 1, 1, 0, -1, 1),
    ]:
        with pytest.raises(ValueError):
            call()


def test_quote_actions_and_hedge_enumeration(calibration):
    state = CausalFeatures()
    state.update(Snapshot("A", 0, ((99, 20),), ((101, 20),)), 0)
    state.variance_rate = 100
    for inventory in [-12, 0, 12]:
        for quoter in [
            OptimalQuoter(),
            OptimalQuoter(
                calibration.forecasts,
                adaptive=True,
                typed_uncertainty=True,
                latency_aware=True,
                uncertainty_weight=1,
            ),
        ]:
            q = quoter.choose(state, 0, inventory, 12, 2, 0, 0.01)
            assert q.bid < q.ask or q.bid_size * q.ask_size == 0
            assert q.bid_size >= 0 and q.ask_size >= 0
            assert inventory + q.bid_size <= 12
            assert inventory - q.ask_size >= -12
    assert choose_hedge(10, 0, 4, 8, 0, 1, 10) == -5
    assert choose_hedge(10, 0, 4, 8, 1000, 1, 10) == 0
    for call in [
        lambda: OptimalQuoter(horizon=0),
        lambda: OptimalQuoter(risk_aversion=-1),
        lambda: OptimalQuoter().choose(CausalFeatures(), 0, 0, 10, 1, 0, 0),
        lambda: choose_hedge(1, 0, 1, 0, 1, 1, 1),
    ]:
        with pytest.raises(ValueError):
            call()


def test_joint_quote_value_against_four_fill_outcomes():
    state = CausalFeatures()
    state.update(Snapshot("A", 0, ((99, 20),), ((101, 20),)), 0)
    state.variance_rate = 16
    quoter = OptimalQuoter(risk_aversion=0.1, max_distance=2)
    q, horizon = 2, quoter.inventory_horizon
    result = quoter.choose(state, 0, q, 12, 2, 0.1, 0)
    gamma = 0.1 * (1 + q / 12)
    values = []
    # Independent exhaustive oracle sums the four joint Bernoulli outcomes.
    menu = [(0, 0)] + [(d, n) for d in [0, 1, 2] for n in [1, 2]]
    for (bd, bn), (ad, an) in product(menu, repeat=2):
        if bn and an and bd + ad == 0:
            continue
        pb, pa = np.exp(-0.6 * bd), np.exp(-0.6 * ad)
        value = 0
        for b, a in product([0, 1], repeat=2):
            probability = (pb if b else 1 - pb) * (pa if a else 1 - pa)
            position = q + b * bn - a * an
            gain = b * bn * (bd - 0.1) + a * an * (ad - 0.1)
            cost = gamma * 16 * horizon * (position**2 - q**2) / 2
            value += probability * (gain - cost)
        values.append(value)
    assert result.value == pytest.approx(max(values))


def test_arrival_calibration_recovers_exposure_likelihood():
    rng = np.random.default_rng(42)
    distance = np.linspace(0, 4, 20)
    exposure = np.full(20, 10000.0)
    counts = rng.poisson(exposure * 3 * np.exp(-0.7 * distance))
    arrival, k = fit_fill_intensity(distance, exposure, counts)
    assert arrival == pytest.approx(3, rel=0.02)
    assert k == pytest.approx(0.7, abs=0.02)
    with pytest.raises(ValueError):
        fit_fill_intensity([0, 1], [1, 1], [0, 0])
    for distance, counts in [([1, 1], [1, 2]), ([0, 1], [1.5, 2])]:
        with pytest.raises(ValueError):
            fit_fill_intensity(distance, [1, 1], counts)


def test_interval_factors_against_all_corners():
    low, high = np.array([-2.0, 1.0]), np.array([3.0, 4.0])
    factors = np.array([[1.0, -2.0], [-1.0, 3.0]])
    oracle = np.max(np.abs(np.array(list(product(*zip(low, high, strict=True)))) @ factors), axis=0)
    np.testing.assert_allclose(interval_factor_risk(low, high, factors), oracle)
    with pytest.raises(ValueError):
        interval_factor_risk([2], [1], [[1]])
    np.testing.assert_array_equal(net_hedge_targets([[7], [-5], [3]], [1], [2]), [2])
    with pytest.raises(ValueError):
        net_hedge_targets([1], [1], [0])


def test_joint_allocator_conserves_capital_and_pending_exposure():
    zero = PortfolioAction("hold", np.zeros(2), np.zeros(3))
    a = PortfolioAction("A", np.array([1.0, 0.0]), np.array([4.0, 3.0, 2.0]), 3, 1)
    b = PortfolioAction("B", np.array([0.0, 1.0]), np.array([5.0, 4.0, 3.0]), 3, 1)

    def run(**kwargs):
        args = dict(
            menus=[[zero, a], [zero, b]],
            current=[0, 0],
            pending_buys=[0, 0],
            pending_sells=[0, 0],
            factors=[[1], [1]],
            factor_limits=[2],
            gross_limit=2,
            capital=3,
            hedge_capacity=1,
        )
        args.update(kwargs)
        return allocate_actions(**args)

    assert run().names == ("hold", "B")
    assert run(capital=6, hedge_capacity=2).names == ("A", "B")
    assert run(pending_buys=[2, 0]).names == ("hold", "hold")
    assert run(probabilities=[0.2, 0.3, 0.5]).names == ("hold", "B")
    # B has mean 3.7 and worst-tail loss -3, so mean minus ES is 6.7.
    assert run(probabilities=[0.2, 0.3, 0.5]).value == pytest.approx(6.7)
    bounded = replace(a, delta=np.zeros(2), buys=np.array([3.0, 0.0]))
    assert run(menus=[[zero, bounded], [zero]]).names == ("hold", "hold")
    for kwargs in [
        {"capital": -1},
        {"alpha": 1},
        {"probabilities": [1]},
        {"menus": [[]]},
        {"factor_limits": [-1]},
        {"current": [10, 0]},
        {"menus": [[replace(a, delta=np.ones(3))]]},
    ]:
        with pytest.raises(ValueError):
            run(**kwargs)


def test_exit_censoring_and_recovery_likelihood():
    rng = np.random.default_rng(3)
    x = rng.normal(size=(100, 2))
    duration = rng.exponential(1, size=100)
    model = ExitRiskModel().fit(x, np.minimum(duration, 1), duration < 1, np.maximum(duration, 1))
    estimate = model.predict([0, 0], 1)
    assert 0 < estimate.failure_upper <= 1 and estimate.neighbours == 30
    assert estimate.loss_es >= 1
    recovered = fit_recovery(x, np.minimum(duration, 1), (duration < 1))
    p = recovered.probability([[0, 0]], 1)[0]
    assert 0.3 < p < 0.9
    assert recovered.probability([[0, 0]], 0)[0] == 0
    assert recovered.probability([[0, 0]], 2)[0] >= p
    for call in [
        lambda: ExitRiskModel().fit([], [], [], []),
        lambda: model.predict([1], 1),
        lambda: fit_recovery(x, -duration, duration < 1),
        lambda: recovered.probability([1], 1),
        lambda: typed_decision([-1], [0], [0], [0]),
    ]:
        with pytest.raises(ValueError):
            call()
    assert typed_decision([1], [1], [1], [1]).shape == (4, 1)


def test_capacity_bellman_agrees_with_monte_carlo():
    solution = solve_capacity(limit=2, capacity=2, steps=4)
    expected = solution.values[0, 2, 2, 0]
    values = np.array([evaluate_capacity(solution, seed) for seed in range(5000)])
    assert values.mean() == pytest.approx(expected, abs=0.12)
    assert np.isfinite(evaluate_capacity(solution, 1, False))
    empty = solve_capacity(limit=1, capacity=0, steps=1)
    assert np.all(empty.actions[..., 0] == 0)
    with pytest.raises(ValueError):
        solve_capacity(limit=0)


def test_futures_account_margin_and_factor_reservations():
    account = FuturesAccount(Fraction(10000), {"A": Instrument("A", 5)})
    fill = Fill("f", "o", "mm", "A", Side.BUY, 100, 2, 0, True)
    assert account.apply(fill, 2)
    assert not account.apply(fill, 2)
    before = account.equity({"A": Fraction(103)})
    account.settle("A", 103)
    assert account.equity({"A": Fraction(103)}) == before
    with pytest.raises(ValueError):
        account.apply(replace(fill, quantity=3))
    risk = RiskBook(account, 12, 100000)
    risk.margin_per_unit = 10000
    assert (
        risk.check(Reservation("A", Side.BUY, 100, 1), {"A": Fraction(103)}) == "margin_unavailable"
    )
    risk.margin_per_unit = 0
    risk.factor_loadings = np.ones((1, 1))
    risk.factor_limits = np.array([1000.0])
    assert risk.check(Reservation("A", Side.BUY, 100, 1), {"A": Fraction(103)}) == "factor_limit"
    assert risk.check(Reservation("A", Side.SELL, 100, 1), {"A": Fraction(103)}) is None


def test_margin_breach_keeps_inventory_until_delayed_executable_exit():
    sim = Simulation(
        Config(
            steps=30,
            policy="none",
            volatility=0,
            accounting="futures",
            capital_cents=1000,
            margin_per_unit=1000,
            tick_cents=5,
            taker_fee_cents=125,
        )
    )
    # A carried position loses collateral value before the delivered margin check.
    carried = Fill("carried", "open", "mm", "A", Side.BUY, 100, 1, 0, True)
    sim.ledger.apply(carried)
    sim.local_ledger.apply(carried)
    sim.last_marks["A"] = Fraction(100)
    sim.observed_marks["A"] = Fraction(40)
    sim.fundamental[:] = 100
    assert sim.margin_guard()
    assert sim.ledger.positions["A"] == sim.local_ledger.positions["A"] == 1
    assert not sim.trading
    result = sim.run()
    assert result.metrics["margin_calls"] == 1
    assert result.metrics["residual_inventory"] == 0
    assert result.metrics["fees_cents"] == 125
    assert all(f["timestamp"] >= 10_000_000 for f in result.fills)
    assert all(o["aggressive"] for o in result.orders if o["action"] == "new")
    assert result.metrics["net_pnl_cents"] == (
        result.metrics["holding_pnl_cents"] + result.metrics["execution_edge_cents"] - 125
    )


def test_cost_aware_hedge_executes_against_the_second_book():
    sim = Simulation(
        Config(
            steps=40,
            policy="none",
            volatility=0,
            symbols=("A", "B"),
            hedge=True,
            hedge_ratio=0.7,
            risk_aversion=100,
        )
    )
    carried = Fill("carried", "open", "mm", "A", Side.BUY, 10000, 5, 0, True)
    sim.ledger.apply(carried)
    sim.local_ledger.apply(carried)
    sim.last_marks.update({"A": Fraction(10000), "B": Fraction(10000)})
    result = sim.run()
    hedges = [f for f in result.fills if f["symbol"] == "B"]
    assert any(f["side"] == -1 for f in hedges)
    assert any(f["side"] == 1 for f in hedges)
    assert all(not f["maker"] for f in hedges)
    assert sum(f["side"] * f["quantity"] for f in hedges) == 0
    assert result.metrics["residual_inventory"] == 0
    assert result.metrics["fees_cents"] == sum(f["quantity"] for f in result.fills)


@pytest.mark.parametrize("family", ["clustered", "jump", "thin"])
def test_market_generators_and_unseen_scenarios(family):
    path = generate_path(42, 500, 3, 0.5, family)
    shifted = generate_path(42, 500, 3, 0.5, family, False)
    np.testing.assert_array_equal(np.sort(path.depth), np.sort(shifted.depth))
    np.testing.assert_array_equal(path.delay, shifted.delay)
    assert path.innovations.shape == (500, 3)
    result = Simulation(
        Config(
            steps=80,
            market_family=family,
            variable_latency=True,
            symbols=("A", "B", "C"),
            correlation=0.5,
        )
    ).run()
    assert np.isfinite(result.metrics["net_pnl_cents"])
    for args in [(0, 0, 1, 0, "jump"), (0, 10, 3, -0.9, "jump"), (0, 10, 1, 0, "missing")]:
        with pytest.raises(ValueError):
            generate_path(*args)


@pytest.mark.parametrize(
    "policy",
    ["probe", "adaptive", "optimal", "latency_optimal", "robust_optimal", "queue_optimal", "hjb"],
)
def test_advanced_controllers_reconcile(policy, calibration):
    result = Simulation(
        Config(seed=1000, steps=100, policy=policy, market_family="clustered"),
        OptimalQuoter(
            calibration.forecasts,
            adaptive=policy == "adaptive",
            latency_aware=policy == "latency_optimal",
            typed_uncertainty=True,
        ),
    ).run()
    m = result.metrics
    assert (
        m["net_pnl_cents"] == m["holding_pnl_cents"] + m["execution_edge_cents"] - m["fees_cents"]
    )
    assert m["peak_inventory"] <= 12
    assert result.models["forecasts"]["fill"]["samples"] > 0


def test_multiplied_futures_and_shared_scenario_allocation():
    for kwargs in [
        dict(accounting="futures", tick_cents=5),
        dict(symbols=("A", "B", "C"), coordinated=True, scenario_allocation=True),
        dict(symbols=("A", "B"), hedge=True, hedge_ratio=0.7),
    ]:
        result = Simulation(Config(steps=150, market_family="thin", **kwargs)).run()
        m = result.metrics
        assert (
            m["net_pnl_cents"]
            == m["holding_pnl_cents"] + m["execution_edge_cents"] - m["fees_cents"]
        )
    withdrawal = inventory_hjb(1, 10, 0.1, [0], fee=100, allow_withdrawal=True)
    assert np.isnan(withdrawal.bid_distance).all()
    assert np.isnan(withdrawal.ask_distance).all()


def test_program_cohorts_and_research_experiments(calibration):
    report = compare(Config(steps=60), "linear", "optimal", (1000, 1001), calibration)
    assert report["empirical_evidence"] is False
    for seeds in [(10, 1000), (1000, 1000), (1000,)]:
        with pytest.raises(ValueError):
            compare(Config(steps=30), "linear", "optimal", seeds, calibration)
    assert (
        shared_hedge_study()["results"]["shared"]["volume"]
        < shared_hedge_study()["results"]["independent"]["volume"]
    )
    assert exit_study(samples=80)["matched_admissions"] == 26
    assert recovery_study(samples=80)["matched_resumptions"] == 26
    assert capacity_study(10)["episodes"] == 10
    with pytest.raises(ValueError):
        capacity_study(1)
    for args in [((0,), 100), ((0, 0), 100), ((0, 1), 10)]:
        with pytest.raises(ValueError):
            calibrate(*args)


@given(st.integers(1, 5), st.integers(1, 10))
def test_active_order_index_matches_slow_oracle(size, steps):
    from mmrl.exchange import Exchange

    exchange = Exchange([Instrument("A")])
    for i in range(steps):
        exchange.submit(f"a{i}", f"owner{i}", "A", Side.BUY, 100, size, i)
    exchange.submit("t", "t", "A", Side.SELL, 99, size, steps, ioc=True)
    expected = [o.order_id for o in exchange.orders.values() if o.remaining and o.status == "live"]
    assert [o.order_id for o in exchange.live("A")] == expected


@pytest.mark.parametrize("n,rho", [(1, -1), (2, -1), (2, 0.5), (3, -0.5), (3, 0), (5, 0.8), (5, 1)])
def test_correlation_root_has_exact_common_and_orthogonal_modes(n, rho):
    from itertools import product

    from mmrl.markets import equicorrelation_root

    root = equicorrelation_root(n, rho)
    signs = np.asarray(list(product([-1, 1], repeat=n)), dtype=float)
    transformed = signs @ root.T
    covariance = transformed.T @ transformed / len(signs)
    expected = np.full((n, n), rho)
    np.fill_diagonal(expected, 1)
    np.testing.assert_allclose(covariance, expected, atol=1e-14)
    np.testing.assert_allclose(root, root.T, atol=0)
    common = np.ones(n)
    np.testing.assert_allclose(root @ common, np.sqrt(1 + (n - 1) * rho) * common, atol=1e-14)
    if n > 1:
        contrast = np.eye(n)[0] - np.eye(n)[1]
        np.testing.assert_allclose(root @ contrast, np.sqrt(1 - rho) * contrast, atol=1e-14)
    for bad_n, bad_rho in [(0, 0), (2, -1.01), (3, -0.51), (2, float("nan")), (2, 1.01)]:
        with pytest.raises(ValueError):
            equicorrelation_root(bad_n, bad_rho)


def test_seeded_paths_and_portfolio_scenarios_do_not_depend_on_eigenvector_choices(monkeypatch):
    from mmrl.derivatives import options_example

    def no_eigenbasis(*args, **kwargs):
        raise AssertionError("A repeated-eigenvalue basis must not define seeded scenarios.")

    monkeypatch.setattr(np.linalg, "eigh", no_eigenbasis)
    generate_path(170, 30, 5, 0.8, "jump")
    config = Config(
        seed=170,
        steps=30,
        symbols=("A", "B", "C"),
        correlation=0.5,
        coordinated=True,
        scenario_allocation=True,
        policy="optimal",
    )
    first, second = Simulation(config).run(), Simulation(config).run()
    assert first.orders == second.orders and first.metrics == second.metrics
    first_option, second_option = (
        options_example(940000, 30).run(),
        options_example(940000, 30).run(),
    )
    assert first_option.orders == second_option.orders
    assert first_option.metrics == second_option.metrics
