from dataclasses import replace
from fractions import Fraction

import numpy as np
import pytest

from mmrl.artifacts import read_json, write_json
from mmrl.control import queue_risk_cost
from mmrl.core import Side, Snapshot
from mmrl.economics import baseline_config
from mmrl.forecasting import Forecasts, TradeIntensity
from mmrl.integrated import RecoveryTracker, ResearchControls
from mmrl.research_models import ExitRiskModel, RecoveryModel, fit_recovery, solve_capacity
from mmrl.simulation import Config, Simulation
from mmrl.training import calibrate, validate_forecasts


@pytest.fixture(scope="module")
def fitted():
    return calibrate(tuple(range(31000, 31008)), 300)


def test_four_target_families_fit_and_validate_out_of_sample(fitted):
    f = fitted.forecasts
    assert f.latency is not None and f.hedge is not None
    assert len(f.latency_ensemble) == len(f.hedge_ensemble) == 3
    assert fitted.auxiliary_counts["latency"] > 0
    assert fitted.auxiliary_counts["hedge"] > 0
    r = validate_forecasts(fitted, (71000, 71001), 300)
    assert r["latency_examples"] > 0 and r["hedge_examples"] > 0
    assert r["latency_mae_ms"] >= 0 and r["hedge_cost_mae_ticks"] >= 0
    assert sum(b["count"] for b in r["reliability"]) == r["orders"]
    x = np.array([0, 2, 1, -11, 0, 3, 0.002])
    restored = Forecasts.restore(f.record())
    np.testing.assert_array_equal(f.auxiliary_errors(x), restored.auxiliary_errors(x))
    # Normalisation is invariant to a change in the hedge target's monetary units.
    scaled = replace(
        f.hedge,
        coefficients=f.hedge.coefficients * 100,
        residual_scale=f.hedge.residual_scale * 100,
    )
    ensemble = tuple(
        replace(m, coefficients=m.coefficients * 100, residual_scale=m.residual_scale * 100)
        for m in f.hedge_ensemble
    )
    changed = replace(f, hedge=scaled, hedge_ensemble=ensemble)
    np.testing.assert_allclose(f.auxiliary_errors(x), changed.auxiliary_errors(x), atol=1e-9)


def test_exit_admission_keeps_risk_reduction_and_roundtrips_models():
    x = np.zeros((20, 7))
    x[:, 0] = np.arange(20)
    model = ExitRiskModel().fit(x, np.full(20, 0.01), np.ones(20), np.full(20, 100))
    control = ResearchControls(exit_model=model)
    sim = Simulation(replace(baseline_config(50), initial_inventory=(5,)), controls=control)
    assert control.restrict(sim, "A", (1, 1)) == (0, 1)
    assert sim.research_rejections > 0
    copy = ResearchControls.restore(control.record())
    assert copy.restrict(sim, "A", (1, 1)) == (0, 1)
    np.testing.assert_array_equal(copy.exit_model.features, model.features)
    broken = model.record()
    broken["scale"] = [0] * 7
    with pytest.raises(ValueError):
        ExitRiskModel.restore(broken)


def test_causal_shock_recovery_and_censoring():
    tracker = RecoveryTracker()

    def book(t, depth):
        return Snapshot("A", t, ((99, depth),), ((101, depth),))

    tracker.observe(book(0, 50), 2_000_000, 1)
    tracker.observe(book(1_000_000, 5), 3_000_000, 1)
    assert tracker.active and tracker.recoveries == 0
    for t in [2, 3, 4]:
        tracker.observe(book(t * 1_000_000, 50), (t + 2) * 1_000_000, 1)
    assert tracker.recoveries == 1 and not tracker.active
    assert sum(r["event"] for r in tracker.rows) == 1
    assert all(r["duration"] > 0 and r["available"] <= 6_000_000 for r in tracker.rows)
    before = len(tracker.rows)
    tracker.observe(book(0, 5), 7_000_000, 1)
    assert len(tracker.rows) == before
    tracker.observe(book(8_000_000, 1), 10_000_000, 1)
    tracker.finish(20_000_000)
    assert tracker.rows[-1]["event"] == 0
    rng = np.random.default_rng(42)
    x = rng.normal(size=(100, 4))
    t = rng.exponential(size=100)
    recovery = fit_recovery(x, np.minimum(t, 1), t < 1)
    restored = RecoveryModel.restore(recovery.record())
    np.testing.assert_array_equal(recovery.probability(x, 1), restored.probability(x, 1))
    record = recovery.record()
    record["scale"] = [0] * 4
    with pytest.raises(ValueError):
        RecoveryModel.restore(record)


@pytest.mark.parametrize("mode", ["static", "dynamic"])
def test_capacity_reserves_inflight_liability_and_funding_reconciles(mode):
    config = replace(
        baseline_config(200),
        symbols=("A", "B"),
        hedge=True,
        quote_secondary=False,
        capacity_policy=mode,
        initial_inventory=(3, 0),
        variable_latency=True,
    )
    solution = solve_capacity(hedge_cost=2, terminal_cost=3)
    controls = ResearchControls(capacity=solution)
    sim = Simulation(config, controls=controls)
    sim.observed_marks.update({"A": Fraction(10000), "B": Fraction(10000)})
    assert not sim.send("A", Side.BUY, 9999, 1)
    assert sim.send("B", Side.SELL, 9999, 3, aggressive=True, purpose="hedge")
    assert sum(sim.capacity_reserved.values()) == 3
    assert not sim.send("B", Side.SELL, 9999, 1, aggressive=True, purpose="hedge")
    assert sim.local_ledger.positions.get("B", 0) == 0
    result = sim.run()
    assert result.metrics["hedged_units"] >= 3
    assert sim.capacity_account.available == sim.capacity_actual_balance
    assert not sim.capacity_reserved
    assert all(a["reserved"] <= a["balance"] for a in result.audit if a["kind"] == "capacity_state")
    restored = ResearchControls.restore(result.models["research"])
    np.testing.assert_array_equal(restored.capacity.actions, solution.actions)


def test_clock_decay_and_queue_second_moment_against_explicit_distribution():
    import math

    intensity = TradeIntensity()
    intensity.observe(2, 0)
    assert intensity.at(50_000_000) == pytest.approx(40 / math.e)
    intensity.observe(1, 50_000_000)
    assert intensity.at(50_000_000) == pytest.approx(40 / math.e + 20)
    with pytest.raises(ValueError):
        intensity.at(0)
    with pytest.raises(ValueError):
        intensity.observe(-1, 60_000_000)
    rate, h = 3, 0.5
    oracle = 0
    for n in range(40):
        quantity = min(3, max(0, n - 2))
        oracle += (
            math.exp(-rate * h)
            * (rate * h) ** n
            / math.factorial(n)
            * ((2 + quantity) ** 2 - 4)
            / 2
        )
    assert queue_risk_cost(2, 3, rate, h, 2, 1, 1) == pytest.approx(oracle)
    with pytest.raises(ValueError):
        queue_risk_cost(0, 1, 1, 1, 0, 0, 1)


def test_external_budget_rejections_and_wealth_transfers():
    sim = Simulation(Config(steps=50, participant_capital_cents=1))
    result = sim.run()
    assert any(r["kind"] == "participant_rejection" for r in result.audit)
    assert result.metrics["net_pnl_cents"] == 0
    healthy = Simulation(replace(baseline_config(200), seed=42000))
    r = healthy.run()
    assert healthy.participants
    assert all(
        abs(q) <= healthy.config.participant_inventory_limit
        for p in healthy.participants.values()
        for q in p.positions.values()
    )
    total = healthy.ledger.equity(healthy.marks()) + sum(
        p.equity(healthy.marks()) for p in healthy.participants.values()
    )
    initial = (
        healthy.config.capital_cents
        + len(healthy.participants) * healthy.config.participant_capital_cents
    )
    assert total == initial - r.metrics["fees_cents"]


def test_compressed_artifacts_are_deterministic(tmp_path):
    a, b = tmp_path / "a.json.gz", tmp_path / "b.json.gz"
    data = {"price": 1, "label": "synthetic"}
    write_json(a, data)
    write_json(b, data)
    assert a.read_bytes() == b.read_bytes()
    assert read_json(a) == data


@pytest.mark.parametrize(
    "settings",
    [
        {"capacity_policy": "unknown"},
        {"capacity_policy": "dynamic"},
        {"symbols": ("A", "B"), "initial_inventory": (1,)},
        {"initial_inventory": (13,)},
        {"hedge_horizon": 0},
        {"initial_inventory": (12,), "capital_cents": 1},
        {"initial_inventory": (3,), "accounting": "futures", "capital_cents": 1000},
        {"hedge_probes": True},
    ],
)
def test_invalid_initial_and_resource_contracts(settings):
    with pytest.raises(ValueError):
        Simulation(Config(**settings))


def test_learned_recovery_can_resume_a_single_unit_quote():
    from unittest.mock import Mock

    model = Mock(spec=RecoveryModel)
    model.probability.return_value = np.array([0.75])
    control = ResearchControls(recovery_model=model, recovery_mode="learned")
    sim = Simulation(baseline_config(50), controls=control)
    book = Snapshot("A", 0, ((9999, 5),), ((10001, 5),))
    sim.features["A"].update(book, 0)
    sim.recovery["A"].active = True
    assert control.restrict(sim, "A", (1, 0)) == (1, 0)
    model.probability.return_value = np.array([0.25])
    assert control.restrict(sim, "A", (1, 1)) == (0, 0)


def test_exit_gate_accounts_for_pending_exposure():
    x = np.zeros((20, 7))
    x[:, 0] = np.arange(20)
    model = ExitRiskModel().fit(x, np.full(20, 0.01), np.ones(20), np.full(20, 100))
    control = ResearchControls(exit_model=model)
    sim = Simulation(replace(baseline_config(50), initial_inventory=(1,)), controls=control)
    assert sim.send("A", Side.SELL, 10001, 2)
    # The sell can turn the position short; another sell increases that liability.
    assert control.restrict(sim, "A", (0, 1)) == (0, 0)


def test_carried_futures_have_a_known_start_mark_before_the_first_feed():
    config = replace(
        baseline_config(100),
        accounting="futures",
        tick_cents=500,
        margin_per_unit=250_000,
        capital_cents=10_000_000,
        gross_limit_cents=100_000_000,
        initial_inventory=(3,),
        feed_delay=20,
        maker_fee_cents=100,
        taker_fee_cents=125,
    )
    sim = Simulation(config)
    assert sim.observed == {}
    assert sim.observed_marks == {"A": Fraction(10000)}
    assert sim.local_ledger.equity(sim.observed_marks) == config.capital_cents
    assert sim.margin_guard() is False
    result = sim.run()
    assert result.metrics["net_pnl_cents"] == (
        result.metrics["holding_pnl_cents"]
        + result.metrics["execution_edge_cents"]
        - result.metrics["fees_cents"]
    )
    calibration = calibrate((32000, 32001), 150, template=config)
    assert calibration.training_config.accounting == "futures"
    assert calibration.training_config.tick_cents == 500
    assert calibration.forecasts.hedge is not None


@pytest.mark.parametrize("mode", ["static", "dynamic"])
def test_capacity_policy_executes_its_single_unit_hedge(mode):
    config = replace(
        baseline_config(100),
        symbols=("A", "B"),
        quote_secondary=False,
        hedge=True,
        capacity_policy=mode,
        initial_inventory=(3, 0),
    )
    controls = ResearchControls(capacity=solve_capacity(hedge_cost=2, terminal_cost=3))
    sim = Simulation(config, controls=controls)
    book = Snapshot("B", 0, ((9999, 20),), ((10001, 20),))
    sim.observed["B"] = book
    sim.observed_marks.update({"A": Fraction(10000), "B": Fraction(10000)})
    sim.features["B"].update(book, 0)
    if mode == "dynamic":
        # Isolate a valid one-unit recommendation from the reference policy.
        controls.capacity.actions[0, 3 + controls.capacity.limit, 3, 0] = (-1, 0, 1)
    sim.decision()
    hedge = [o for o in sim.order_log if o.get("purpose") == "hedge"]
    assert len(hedge) == 1 and hedge[0]["quantity"] == 1
    result = sim.run()
    assert any(f["order_id"] == hedge[0]["order_id"] for f in result.fills)
    assert result.metrics["hedged_units"] >= 1


def test_calibration_preserves_per_book_money_units_and_rejects_calendar_step_labels():
    from mmrl.training import probe_config

    template = Config(
        symbols=("X", "Y"),
        tick_values=(1, 5),
        fee_values=((0, 1), (2, 3)),
        news_steps=(200,),
        joint_hedge_impact=True,
        hedge=True,
    )
    probe = probe_config(1, 100, "simple", template)
    assert probe.tick_values == (1, 5, 5) and probe.fee_values == ((0, 1), (2, 3), (2, 3))
    assert probe.news_steps == () and not probe.joint_hedge_impact
    with pytest.raises(ValueError):
        probe_config(1, 100, "simple", replace(template, world_interval_ms=1000))
