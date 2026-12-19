from dataclasses import replace
from fractions import Fraction

import numpy as np
import pytest

from mmrl.control import OptimalQuoter
from mmrl.core import Side
from mmrl.economics import (
    analytical_session,
    baseline_config,
    expected_flat_inventory,
    run_economic_audit,
)
from mmrl.forecasting import Forecasts
from mmrl.simulation import Config, Simulation
from mmrl.training import calibrate


def test_exact_inventory_distribution_and_spread_accounting():
    assert expected_flat_inventory(2, 1) == pytest.approx(1)
    assert expected_flat_inventory(10, 0) == 0
    assert analytical_session(1, steps=1, probability=1)["expected_pnl_cents"] == -1
    for seed in range(20):
        r = analytical_session(seed, steps=30, probability=0.7, spread=3, maker_fee=1, taker_fee=2)
        oracle = 2 * r["fills"] - 5 * abs(r["pre_exit_inventory"])
        assert r["net_pnl_cents"] == oracle
        assert r["terminal_inventory"] == 0


@pytest.mark.parametrize("adverse_jump", [0, 3])
def test_known_expected_profit_and_adverse_selection_loss(adverse_jump):
    rows = [analytical_session(seed, steps=30, adverse_jump=adverse_jump) for seed in range(1000)]
    pnl = np.array([r["net_pnl_cents"] for r in rows])
    expected = rows[0]["expected_pnl_cents"]
    assert abs(pnl.mean() - expected) < 4 * pnl.std(ddof=1) / np.sqrt(len(pnl))
    assert (expected > 0) == (adverse_jump == 0)


def test_external_marks_do_not_move_with_own_quotes():
    sim = Simulation(Config(steps=1))
    sim.exchange.submit("b", "external", "A", Side.BUY, 99, 10, 0)
    sim.exchange.submit("a", "external", "A", Side.SELL, 101, 10, 0)
    sim.exchange.submit("own", "mm", "A", Side.BUY, 100, 2, 0)
    assert sim.exchange.snapshot("A").mid == Fraction(201, 2)
    assert sim.marks()["A"] == 100
    sim.exchange.cancel("own", 0)
    assert sim.marks()["A"] == 100
    assert sim.exchange.snapshot("A", "mm").bids == ((99, 10),)


def test_atomic_world_does_not_deliver_intermediate_replacement_books():
    sim = Simulation(Config(steps=1, feed_delay=0, policy="none"))
    result = sim.run()
    books = [r for r in result.audit if r["kind"] == "feed"]
    assert len(books) == 1
    assert books[0]["book"]["bids"] and books[0]["book"]["asks"]


def test_budgeted_baseline_and_full_factorial_attribution():
    audit = run_economic_audit((61000, 61001), 60)
    assert len(audit["factorial"]) == 32
    effects = sum(x["pnl_effect_cents"] for x in audit["shapley_effects"])
    off = np.mean([r["net_pnl_cents"] for r in audit["factorial"][0]["rows"]])
    on = np.mean([r["net_pnl_cents"] for r in audit["factorial"][-1]["rows"]])
    assert effects == pytest.approx(on - off)
    rows = [
        Simulation(replace(baseline_config(300), seed=41000 + i)).run().metrics for i in range(12)
    ]
    assert np.mean([r["net_pnl_cents"] for r in rows]) > 0
    assert all(r["peak_inventory"] <= 12 for r in rows)
    assert all(
        r["execution_edge_cents"]
        == r["maker_edge_cents"] + r["hedge_edge_cents"] + r["exit_edge_cents"]
        for r in rows
    )


def test_batched_predictions_match_individual_models():
    calibration = calibrate((10, 11), 150)
    forecasts = calibration.forecasts
    x = np.arange(21, dtype=float).reshape(3, 7) / 10
    batch = forecasts.predict_actions(x)
    for i, row in enumerate(x):
        np.testing.assert_allclose(batch[i, :3], forecasts.estimate(row), atol=1e-12)
        assert batch[i, 3] == pytest.approx(forecasts.fill_uncertainty(row))
    restored = Forecasts.restore(forecasts.record())
    np.testing.assert_array_equal(batch, restored.predict_actions(x))
    assert OptimalQuoter(restored).forecasts is restored


@pytest.mark.parametrize(
    "kwargs",
    [
        {"informed_fraction": -1},
        {"flow_probability": float("nan")},
        {"background_size": 0},
        {"background_spread": 0},
        {"quote_distance": -1},
    ],
)
def test_invalid_economic_parameters(kwargs):
    with pytest.raises(ValueError):
        Config(**kwargs)


def test_invalid_analytical_parameters():
    for args in [(0, 0.5), (2, -1)]:
        with pytest.raises(ValueError):
            expected_flat_inventory(*args)
    with pytest.raises(ValueError):
        analytical_session(1, spread=0)
    with pytest.raises(ValueError):
        run_economic_audit((1, 1), 50)


@pytest.mark.parametrize("side", [1, -1])
@pytest.mark.parametrize("move", [1, -1])
def test_forecast_reference_reconciles_entry_edge_and_future_value(side, move):
    from types import SimpleNamespace

    from mmrl.simulation import STEP_NS
    from mmrl.training import label_probes

    observed_mid = 10000
    price = observed_mid - side
    future_mid = observed_mid + 3 * move * side
    sim = SimpleNamespace(
        config=Config(steps=100),
        now=200 * STEP_NS,
        mark_history=[
            (0, "A", observed_mid),
            (10 * STEP_NS, "A", observed_mid + move * side),
            (30 * STEP_NS, "A", future_mid),
        ],
    )
    result = SimpleNamespace(
        orders=[
            {
                "action": "new",
                "aggressive": False,
                "features": [0] * 7,
                "time": 0,
                "order_id": "o",
                "symbol": "A",
                "observed_mid": observed_mid,
            }
        ],
        fills=[
            {
                "order_id": "o",
                "timestamp": 10 * STEP_NS,
                "side": side,
                "pre_mid": observed_mid + move * side,
            }
        ],
    )
    row = label_probes(sim, result, 20)[0]
    entry_edge = side * (observed_mid - price)
    assert row["markout"] == 3 * move
    assert entry_edge + row["markout"] == side * (future_mid - price)
    assert side * (future_mid - price) == (4 if move == 1 else -2)
    assert row["end"] == sim.now
