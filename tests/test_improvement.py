"""Independent price/risk examples, chronological selection and unchanged fills."""

import copy
import runpy
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from mmrl.artifacts import write_json
from mmrl.empirical import collect_market
from mmrl.empirical_program import run_empirical
from mmrl.execution import PassiveReplay, ReplaySettings
from mmrl.feed import BookPoint
from mmrl.improvement import (
    DiagnosedReplay,
    QuoteControl,
    book_features,
    control_grid,
    fit_short_forecast,
    robust_selection,
    run_improvement,
)

FIXTURE = runpy.run_path(str(Path(__file__).parents[1] / "scripts/make_event_fixture.py"))


def point(time=0):
    return BookPoint(time, time, time, "1", ((100, 3), (99, 2)), ((101, 1), (102, 2)), 4)


def test_microprice_and_quadratic_inventory_reservation_are_independent():
    p = point()
    assert book_features(p)[:3] == [0.5, 0.125, 0.5]
    settings = ReplaySettings("X", 1250, 0, 10**12)
    engine = DiagnosedReplay(
        settings, "visible_queue", control=QuoteControl("a", 100, 1.0, microprice_weight=1)
    )
    assert engine.prices(p, 0) == [("B", 100), ("A", 102)]
    engine.local_position = 1
    assert engine.prices(p, 0) == [("B", 99), ("A", 101)]
    engine.local_position = -1
    assert engine.prices(p, 0) == [("B", 100), ("A", 103)]
    # Post-only clips remain valid even for extreme targets.
    engine.local_position = 20
    assert engine.prices(p, 0)[1][1] > p.bids[0][0]
    engine.local_position = -20
    assert engine.prices(p, 0)[0][1] < p.asks[0][0]
    with pytest.raises(ValueError):
        book_features(replace(p, asks=()))


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(name=""),
        dict(decision_ns=0),
        dict(decision_ns=True),
        dict(inventory_penalty_ticks=-1),
        dict(inventory_penalty_ticks=float("nan")),
        dict(forecast_weight=2),
        dict(microprice_weight=-1),
    ],
)
def test_control_contract(kwargs):
    with pytest.raises(ValueError):
        QuoteControl(**(dict(name="a", decision_ns=1, inventory_penalty_ticks=1) | kwargs))


def test_forecast_does_not_read_policy_validation_or_evaluation():
    points = collect_market(iter(FIXTURE["fixture_events"](600)), (), sample_ns=100_000_000).points
    report = fit_short_forecast(points, 10 * 10**9, 20 * 10**9, 40 * 10**9, 100_000_000)
    assert report["weight"] == 0  # Zero wins ties and prevents gratuitous forecasts.
    assert report["model"]["cutoff"] == 10 * 10**9
    changed = [
        replace(
            p,
            bids=tuple((a + 100, q) for a, q in p.bids),
            asks=tuple((a + 100, q) for a, q in p.asks),
        )
        if p.recv_ns >= 40 * 10**9
        else p
        for p in points
    ]
    altered = fit_short_forecast(changed, 10 * 10**9, 20 * 10**9, 40 * 10**9, 100_000_000)
    assert altered["model"] == report["model"] and altered["weight"] == report["weight"]
    with pytest.raises(ValueError):
        fit_short_forecast(points, 20, 10, 40, 1)
    with pytest.raises(ValueError):
        fit_short_forecast(points[:1], 10, 20, 40, 1)


def row(hourly, drawdown=0, fills=10, service=100):
    return dict(
        filled_units=fills,
        maximum_drawdown_cents=drawdown,
        diagnostics=dict(
            hourly_pnl_cents={str(i): p for i, p in enumerate(hourly)}, quote_unit_seconds=service
        ),
    )


def test_robust_selection_resists_one_hour_winner_and_rejects_inactivity():
    rows = {
        "fragile": row([-100, 500]),
        "stable": row([100, 100]),
        "inactive": row([1000, 1000], fills=0),
    }
    r = robust_selection(rows)
    assert r["selected"] == "stable"
    assert r["scores"]["fragile"] == pytest.approx(-100)
    assert r["scores"]["stable"] == 100
    rows["thin"] = row([2000, 2000], service=1)
    assert robust_selection(rows)["selected"] == "stable"
    for value in [{}, {"a": row([0], fills=0)}]:
        with pytest.raises(ValueError):
            robust_selection(value)
    with pytest.raises(ValueError):
        robust_selection(rows, minimum_quote_fraction=-1)


def test_diagnostics_leave_actual_legacy_fills_and_pnl_unchanged():
    settings = ReplaySettings("X", 100, 0, 60 * 10**9, decision_ns=10**9)
    legacy = PassiveReplay(settings, "visible_queue")
    diagnosed = DiagnosedReplay(settings, "visible_queue")
    from mmrl.feed import reconstruct

    for p, b, book in reconstruct(iter(FIXTURE["fixture_events"](600))):
        legacy.update(p, b, book)
        diagnosed.update(p, b, book)
    old, new = legacy.finish(), diagnosed.finish()
    for key in old:
        assert old[key] == new[key]
    assert legacy.fills == diagnosed.fills
    assert sum(new["diagnostics"]["hourly_pnl_cents"].values()) == new["marked_pnl_cents"]
    assert sum(new["diagnostics"]["exposure_seconds"].values()) > 0
    assert new["diagnostics"]["quote_unit_seconds"] > 0
    # A controller is never allowed to see the actual account position before its report.
    diagnosed.local_position = 0
    if diagnosed.account.positions.get("X", 0) == 0:
        diagnosed.account.positions["X"] = 1
    c = QuoteControl("test", 100, 1.0)
    diagnosed.control = c
    assert diagnosed.prices(point(), 0) == [("B", 100), ("A", 101)]


def test_fitted_signal_expires_and_hard_limits_stay_in_shared_engine():
    settings = ReplaySettings("X", 100, 0, 1000, forecast_horizon_ns=100)
    engine = DiagnosedReplay(
        settings,
        "visible_queue",
        control=QuoteControl("a", 100, 1.0, forecast_weight=1),
        signals=[(0, 100.5, 100.0)],
    )
    assert engine.prices(point(), 0) == [("B", 100), ("A", 102)]
    assert engine.prices(point(), 100) == [("B", 100), ("A", 101)]
    assert len(control_grid()) == 6


def test_complete_fixed_protocol_preserves_legacy_results(tmp_path):
    spec = FIXTURE["write_fixture"](tmp_path)
    old = run_empirical(
        tmp_path / "mbo.csv",
        spec,
        20 * 10**9,
        40 * 10**9,
        probe_stride=1,
        generated_seconds=3,
        generated_seeds=(7,),
    )
    record = tmp_path / "old.json"
    write_json(record, old)
    report = run_improvement(
        tmp_path / "mbo.csv",
        spec,
        10 * 10**9,
        20 * 10**9,
        40 * 10**9,
        old["protocol"]["replay_end"],
        legacy_record=record,
        minimum_fills=0,
    )
    assert len(report["legacy_compatibility"]) == 12
    assert all(report["legacy_compatibility"].values())
    assert set(report["rows"]["test"]["trade_through"]) == {
        *(f"legacy_{s}" for s in [0.0, 0.5, 1.0]),
        *(c.name for c in control_grid()),
    }
    for mode, s in report["selection"].items():
        assert report["selected_test"][mode] == report["rows"]["test"][mode][s["selected"]]
    bad = copy.deepcopy(old)
    bad["input"]["mbo_sha256"] = "bad"
    write_json(record, bad)
    with pytest.raises(ValueError):
        run_improvement(tmp_path / "mbo.csv", spec, 10, 20, 40, 60, legacy_record=record)
    with pytest.raises(ValueError):
        run_improvement(tmp_path / "mbo.csv", spec, 20, 10, 40, 60, legacy_record=record)


def test_execution_edge_split_has_an_independent_numeric_oracle():
    script = Path(__file__).parents[1] / "scripts/diagnose_execution_losses.py"
    diagnosis = runpy.run_path(str(script))["PricingDiagnosis"]
    from mmrl.execution import VirtualQuote

    settings = ReplaySettings("X", 100, 0, 100)
    engine = diagnosis(settings)
    engine.previous = replace(point(), asks=((102, 1),))  # Previous mid 101.
    quote = VirtualQuote(1, "B", 100)
    after = replace(point(2), bids=((98, 1),), asks=((101, 1),))  # New mid 99.5.
    engine.fill(quote, after)
    assert engine.pre_event_edge == 100
    assert engine.event_mark_change == -150
    assert engine.edge == -50
    assert engine.pre_event_edge + engine.event_mark_change == engine.edge
    assert engine.account.fees == 100
    unknown = diagnosis(settings)
    unknown.fill(VirtualQuote(1, "B", 100), after)
    assert unknown.missing_previous_marks == 1 and unknown.unattributed_edge == -50


def test_clock_forecast_waits_until_all_timestamp_ties_are_past():
    from mmrl.forecasting import FittedModel
    from mmrl.improvement import forecast_signals

    model = FittedModel(
        np.zeros(6), np.ones(6), np.array([1.0, 0, 0, 0, 0, 0, 0]), False, 0, 3, 0.0
    )
    forecast = dict(model=model.record(), weight=1.0)
    signals = forecast_signals([point()], forecast, 0)
    assert signals[0][0] == 1
    control = QuoteControl("tied", 100, 1.0, forecast_weight=1.0)
    replay = DiagnosedReplay(
        ReplaySettings("X", 100, 0, 1000, forecast_horizon_ns=99),
        "visible_queue",
        control=control,
        signals=signals,
    )
    # The clock book can contain later records at time zero. It is not visible yet.
    assert replay.prices(point(), 0) == [("B", 100), ("A", 101)]
    assert replay.prices(point(1), 1) == [("B", 100), ("A", 102)]
    assert replay.prices(point(100), 100) == [("B", 100), ("A", 101)]
    assert forecast_signals([], forecast, 0) == []
