"""Independent symmetry, target-convention and utility oracles for the new heads."""

import copy
import itertools
import runpy
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from mmrl.execution import ReplaySettings
from mmrl.execution_value import (
    ExecutionValueReplay,
    fit_execution_heads,
    fit_observational_value,
    pair_value,
    shrink_markout,
)
from mmrl.feed import BookPoint, reconstruct
from mmrl.forecasting import Forecasts, execution_features


def examples(count=400):
    rng = np.random.default_rng(42)
    rows = []
    for i in range(count):
        imbalance, side = float(rng.uniform(-1, 1)), 1 if i % 2 else -1
        filled = int(i % 3 != 0)
        rows.append(
            dict(
                features=[imbalance, 2, side, float(i % 4), np.log1p(i % 8), 0.2, 0],
                start=i,
                end=i + 1,
                filled=filled,
                markout=0.3 + 2 * side * imbalance if filled else None,
            )
        )
    return rows


def observed():
    return [
        dict(
            features=r["features"],
            start=r["start"],
            end=r["end"],
            target=r["filled"],
            markout_ticks=r["markout"],
        )
        for r in examples()
    ]


def test_reflection_features_and_signed_interactions_have_a_hand_oracle():
    x = np.array([0.5, 2, -1, 1.5, 3, 0.2, 0.1])
    expected = [-0.5, 0.5, 0.25, 2, 1.5, 3, 0.2, 0.1, -0.75, -1.5, 4.5, 2.25]
    assert execution_features(x)[0].tolist() == expected
    reflected = x.copy()
    reflected[[0, 2]] *= -1
    assert np.array_equal(execution_features(x), execution_features(reflected))
    for bad in [x[:-1], [float("nan")] * 7, [2, 2, 1, 1, 1, 1, 1], [0, 2, 0, 1, 1, 1, 1]]:
        with pytest.raises(ValueError):
            execution_features(bad)


def test_signed_signal_recovery_and_serialization_preserve_actions():
    rows = examples()
    model = fit_execution_heads(rows, 1000)
    x = np.array([r["features"] for r in rows])
    y = np.array([0.3 + 2 * a[0] * a[2] for a in x])
    prediction = model.predict_actions(x)
    assert np.mean((prediction[:, 1] - y) ** 2) < 0.05
    linear = fit_execution_heads(rows, 1000, feature_map="identity")
    assert np.mean((linear.predict_actions(x)[:, 1] - y) ** 2) > 0.5
    with pytest.raises(ValueError):
        fit_execution_heads(rows, 1000, feature_map="unregistered")
    restored = Forecasts.restore(model.record())
    assert restored.feature_map == "execution"
    assert np.array_equal(prediction, restored.predict_actions(x))
    # BLAS may associate a scalar dot product differently from a batched GEMM.
    np.testing.assert_allclose(model.estimate(x[0]), prediction[0, :3], rtol=0, atol=1e-12)
    assert model.fill_uncertainty(x[0]) == 0
    assert model.auxiliary_errors(x[:2]).shape == (2, 2)
    zero = shrink_markout(model, 0)
    assert np.all(zero.predict_actions(x)[:, 1] == 0)
    assert np.any(model.predict_actions(x)[:, 1] != 0)
    with pytest.raises(ValueError):
        shrink_markout(model, -1)
    with pytest.raises(ValueError):
        shrink_markout(replace(model, ensemble=(model.markout,)), 1)
    for name in ["wrong", "identity"]:
        bad = model.record() | {"feature_map": name}
        if name == "wrong":
            with pytest.raises(ValueError):
                Forecasts.restore(bad)
    with pytest.raises(ValueError):
        fit_execution_heads(rows, 100)
    linear = Forecasts(model.fill, model.markout)
    bad = linear.record()
    bad["fill"] = copy.deepcopy(bad["fill"])
    bad["fill"]["mean"] = bad["fill"]["mean"][:-1]
    with pytest.raises(ValueError):
        Forecasts.restore(bad | {"feature_map": "execution"})


def test_pair_value_equals_four_outcome_enumeration_without_double_edge():
    pb, ps, mb, ms, inventory, fee, penalty = 0.3, 0.7, 2, -0.25, 1, 0.1, 0.4
    expected = 0.0
    for buy, sell in itertools.product([0, 1], repeat=2):
        probability = (pb if buy else 1 - pb) * (ps if sell else 1 - ps)
        money = buy * (mb - fee) + sell * (ms - fee)
        risk = penalty * ((inventory + buy - sell) ** 2 - inventory**2) / 2
        expected += probability * (money - risk)
    assert pair_value(pb, ps, mb, ms, inventory, fee, penalty) == pytest.approx(expected)
    assert pair_value(1, 1, 2, 2, 0, 0.1, 10) == pytest.approx(3.8)
    for args in [(2, 0, 0, 0, 0, 0, 0), (0, 0, 0, 0, 0, -1, 0), (0, 0, float("nan"), 0, 0, 0, 0)]:
        with pytest.raises(ValueError):
            pair_value(*args)


def test_observational_head_ignores_future_rows_and_retains_total_markout_target():
    rows = observed()
    model = fit_observational_value(rows, 1000)
    future = [
        dict(r, start=r["start"] + 1000, end=r["end"] + 1000, markout_ticks=1000000) for r in rows
    ]
    assert fit_observational_value(rows + future, 1000) == model
    assert "includes edge" in model["target"]
    assert model["training_fills"] == sum(r["target"] for r in rows)


@pytest.mark.parametrize("mode", ["trade_through", "visible_queue"])
def test_new_replay_keeps_pending_limits_and_signed_trade_accounting(mode):
    model = fit_observational_value(observed(), 1000)
    settings = ReplaySettings("X", 100, 0, 60 * 10**9)
    settings = replace(settings, start_ns=1000)
    engine = ExecutionValueReplay(settings, mode, model)
    fixture = runpy.run_path(str(Path(__file__).parents[1] / "scripts/make_event_fixture.py"))
    for point, batch, book in reconstruct(iter(fixture["fixture_events"](600))):
        engine.update(point, batch, book)
        assert abs(engine.account.positions.get("X", 0)) <= settings.inventory_limit
    result = engine.finish()
    assert result["marked_pnl_cents"] == pytest.approx(
        result["execution_edge_cents"] + result["holding_pnl_cents"] - result["fees_cents"]
    )
    point = BookPoint(0, 0, 1, "X", ((100, 10), (99, 2)), ((101, 10), (102, 2)), 4)
    first = engine.prices(point, 1000)
    engine.account.positions["X"] = 1
    assert engine.prices(point, 1000) == first
    for side, price in first:
        assert price < 101 if side == "B" else price > 100
    for kwargs in [dict(weight=2), dict(penalty=-1), dict(weight=float("nan"))]:
        with pytest.raises(ValueError):
            ExecutionValueReplay(settings, mode, model, **kwargs)
    with pytest.raises(ValueError):
        ExecutionValueReplay(replace(settings, start_ns=0), mode, model)


def test_target_schema_guard_rejects_mixing_conditional_change_and_total_markout():
    model = fit_observational_value(observed(), 1000)
    settings = ReplaySettings("X", 100, 1000, 100000)
    for changed in [dict(target_kind="midpoint_change"), dict(cutoff=999)]:
        with pytest.raises(ValueError):
            ExecutionValueReplay(settings, "visible_queue", model | changed)


def test_complete_conditional_replay_retains_every_reference_and_failed_candidate(tmp_path):
    from mmrl.empirical_program import run_empirical

    root = Path(__file__).parents[1]
    fixture = runpy.run_path(str(root / "scripts/make_event_fixture.py"))
    spec = fixture["write_fixture"](tmp_path)
    old = run_empirical(
        tmp_path / "mbo.csv",
        spec,
        30 * 10**9,
        40 * 10**9,
        probe_stride=1,
        generated_seconds=3,
        generated_seeds=(7,),
    )
    runner = runpy.run_path(str(root / "scripts/run_conditional_replay.py"))["run"]
    result = runner(
        tmp_path / "mbo.csv",
        spec,
        old,
        20 * 10**9,
        30 * 10**9,
        40 * 10**9,
        old["protocol"]["replay_end"],
    )
    assert not result["empirical_promotion_approved"]
    assert len(result["legacy_compatibility"]) == 12
    assert all(result["legacy_compatibility"].values())
    for fold in result["rows"].values():
        for policies in fold.values():
            assert len(policies) == 10
            for row in policies.values():
                assert row["marked_pnl_cents"] == pytest.approx(
                    row["execution_edge_cents"] + row["holding_pnl_cents"] - row["fees_cents"]
                )
    bad = copy.deepcopy(old)
    bad["input"]["mbo_sha256"] = "changed"
    with pytest.raises(ValueError):
        runner(tmp_path / "mbo.csv", spec, bad, 20, 30, 40, 60)


def test_state_risk_coefficient_and_quote_rule_use_only_delivered_variance():
    from mmrl.control import OptimalQuoter
    from mmrl.core import Snapshot
    from mmrl.execution_value import VolatilityRiskQuoter
    from mmrl.forecasting import CausalFeatures

    controller = VolatilityRiskQuoter(volatility_anchor=2)
    assert controller.coefficient(0) == 0.01
    assert controller.coefficient(4) == pytest.approx(0.055)
    assert controller.coefficient(40000) < 0.1
    features = CausalFeatures(variance_rate=4)
    snapshot = Snapshot("X", 0, ((99, 2),), ((101, 2),))
    features.update(snapshot, 0)
    expected = OptimalQuoter(risk_aversion=0.055).choose(features, 0, 1, 2, 1, 0.1, 0.002)
    assert controller.choose(features, 0, 1, 2, 1, 0.1, 0.002) == expected
    assert controller.risk_aversion == 0.03
    with pytest.raises(ValueError):
        controller.choose(CausalFeatures(), 0, 0, 2, 1, 0, 0)
    assert controller.risk_aversion == 0.03  # Restored after a failed quote as well.
    for value in [0, -1, float("nan")]:
        with pytest.raises(ValueError):
            VolatilityRiskQuoter(volatility_anchor=value)
    for variance in [-1, float("inf")]:
        with pytest.raises(ValueError):
            controller.coefficient(variance)
