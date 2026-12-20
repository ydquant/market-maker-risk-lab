"""Mature-label chronology, censored observations and fitted-generator boundaries."""

import copy
import json
import runpy
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from mmrl.cli import main
from mmrl.empirical import (
    RateWindow,
    collect_market,
    fidelity,
    fit_conditional_markouts,
    fit_event_rates,
    fit_observed_orders,
    fit_returns,
    generated_events,
    vector,
)
from mmrl.empirical_program import profile_feed, run_empirical
from mmrl.execution import return_signals
from mmrl.feed import FeedAudit, FeedEvent, reconstruct
from mmrl.forecasting import FittedModel

FIXTURE = runpy.run_path(str(Path(__file__).parents[1] / "scripts/make_event_fixture.py"))


@pytest.fixture(scope="module")
def market():
    return collect_market(
        iter(FIXTURE["fixture_events"](1200)), (40 * 10**9, 80 * 10**9), probe_stride=1
    )


def test_first_fill_markout_deadline_and_train_cutoffs(market):
    filled = [r for r in market.probes if r["filled"]]
    unfilled = [r for r in market.probes if not r["filled"]]
    assert filled and unfilled and all(r["target"] == 1 for r in filled)
    assert all(r["end"] - r["start"] == 150_000_000 for r in filled)
    assert all(r["end"] - r["start"] == 100_000_000 for r in unfilled)
    assert all(r["markout_ticks"] is None for r in unfilled)
    assert all(np.isfinite(r["markout_ticks"]) for r in filled)
    assert market.audit.counts["censored_probes"] > 0
    model = fit_observed_orders(market, 40 * 10**9, 80 * 10**9)
    assert model["model"]["cutoff"] == 40 * 10**9
    assert model["training_count"] == sum(r["end"] < 40 * 10**9 for r in market.probes)
    assert sum(r["count"] for r in model["test"]["reliability"]) == model["test"]["count"]
    assert 0 <= model["test"]["brier"] <= 1
    baseline = model["training_prior"]
    actual = [r["target"] for r in market.probes if r["start"] >= 80 * 10**9]
    assert model["test"]["constant_prior_brier"] == pytest.approx(
        np.mean((baseline - np.array(actual)) ** 2)
    )
    modified = copy.deepcopy(market)
    for r in modified.probes:
        if r["start"] >= 80 * 10**9:
            r["target"] = 1 - r["target"]
    assert fit_observed_orders(modified, 40 * 10**9, 80 * 10**9)["model"] == model["model"]
    markouts = fit_conditional_markouts(market, 40 * 10**9, 80 * 10**9)
    assert markouts["test_count"] > 3 and markouts["mae_ticks"] >= 0


def test_unconditional_forecast_does_not_consume_fill_labels(market):
    report = fit_returns(market.points, 40 * 10**9, 80 * 10**9, 10**9)
    model = FittedModel.restore(report["model"])
    signals = return_signals(market.points, model)
    assert signals[0][0] >= model.cutoff and all(np.isfinite(x[2]) for x in signals)
    assert report["test"]["zero_forecast_mae_ticks"] == 0  # Designed constant-mid clock fixture.
    shifted = [
        replace(p, recv_ns=p.recv_ns + (10**9 if i % 2 else 0)) for i, p in enumerate(market.points)
    ]
    with pytest.raises(ValueError):
        fit_returns(shifted[:3], 40 * 10**9, 80 * 10**9, 10**9)


def test_fitted_event_rates_have_independent_count_exposure_oracle(market):
    report = fit_event_rates(market, 40 * 10**9)
    window = market.windows[0]
    exposure = sum(window.exposure_seconds.values())
    assert report["exposure_seconds"] == exposure
    for bucket, counts in window.counts.items():
        for kind in ["A", "C", "M", "T"]:
            pooled = sum(c[kind] for c in window.counts.values()) / exposure
            assert report["rates"][str(bucket)][kind] == pytest.approx(
                (counts[kind] + pooled) / (window.exposure_seconds.get(bucket, 0) + 1)
            )
    # Mutating test events cannot enter the fitted generator.
    changed = copy.deepcopy(market)
    changed.windows[-1].counts = {1: {"A": 10**9}}
    assert fit_event_rates(changed, 40 * 10**9) == report
    with pytest.raises(ValueError):
        fit_event_rates(market, 41 * 10**9)
    with pytest.raises(ValueError):
        fit_event_rates(replace(market, windows=[RateWindow()]), 40 * 10**9)
    with pytest.raises(ValueError):
        fit_event_rates(replace(market, points=[]), 40 * 10**9)


def test_zero_time_messages_still_count_and_executions_not_double_counted():
    rows = list(FIXTURE["fixture_events"](5))
    data = collect_market(iter(rows), (), probe_stride=1)
    total = sum(v["T"] for v in data.windows[0].counts.values())
    assert total == 5
    cancellations = sum(v["C"] for v in data.windows[0].counts.values())
    assert cancellations == 4  # One non-fill cancellation per subsequent step.
    window = RateWindow()
    point, _, _ = list(reconstruct(iter(rows)))[1]
    window.observe(point, tuple(replace(e, recv_ns=0) for e in rows[-3:]), 10)
    assert sum(c["T"] for c in window.counts.values()) == 1


def test_resets_gaps_and_silence_censor_instead_of_fabricating_negatives():
    rows = list(FIXTURE["fixture_events"](3))
    last = rows[-1]
    gap = FeedEvent(100, 50 * 10**9, 50 * 10**9, "1", "N", "N", None, 0, 0, last.sequence + 1)
    data = collect_market(iter(rows + [gap]), (), probe_stride=1)
    assert data.audit.counts["silence_segments"] == 1
    assert data.audit.counts["silence_censored_probes"] > 0
    assert len(data.points) == 0  # A 50-second stale carry is not continuous market evidence.
    reset = [replace(e, recv_ns=e.recv_ns + 10**9, event_ns=e.event_ns + 10**9) for e in rows]
    broken = replace(
        gap,
        action="C",
        side="B",
        price=100,
        size=1,
        order_id=999,
        recv_ns=500_000_000,
        event_ns=500_000_000,
    )
    data = collect_market(iter(rows + [broken] + reset), (), probe_stride=1)
    assert (
        data.audit.counts["invalid_records"] == 1
        and data.audit.counts["snapshot_censored_probes"] > 0
    )
    different = [replace(e, instrument="2") for e in reset]
    with pytest.raises(ValueError):
        collect_market(iter(rows + different), ())
    with pytest.raises(ValueError):
        collect_market(iter([]), (2, 1))
    with pytest.raises(ValueError):
        collect_market(iter([]), (), sample_ns=0)


def test_generator_is_seeded_finite_and_reconstructs(market):
    profile = fit_event_rates(market, 40 * 10**9)
    a = list(generated_events(profile, 99, 10**9))
    assert a == list(generated_events(profile, 99, 10**9))
    assert a != list(generated_events(profile, 100, 10**9))
    assert a[-1].recv_ns == 10**9
    audit = FeedAudit()
    points = [p for p, _, _ in reconstruct(iter(a), audit=audit)]
    assert points and not audit.errors
    assert all(p.bids[0][0] < p.asks[0][0] for p in points if p.bids and p.asks)
    capped = list(generated_events(profile, 99, 10**12, max_events=1))
    assert capped[-1].recv_ns < 10**12
    with pytest.raises(ValueError):
        list(generated_events(profile, 0, 0))
    with pytest.raises(ValueError):
        list(generated_events(profile, 0, 10, max_events=0))
    no_events = profile | {"rates": {}, "global_rates": {"A": 0}}
    assert list(generated_events(no_events, 0, 100))[-1].recv_ns == 0


def test_fidelity_retains_missing_conditions_and_clock_gaps(market):
    points = market.points[:10]
    result = fidelity(points, points)
    assert result["spread"]["distance"]["wasserstein"] == 0
    assert result["bid_heavy"]["distance"] is None
    assert "returns" not in fidelity(points[:1], points[:1])
    with pytest.raises(ValueError):
        fidelity([], points)
    invalid = replace(points[0], asks=())
    with pytest.raises(ValueError):
        vector(invalid, "B", 1, 0, 0)
    assert np.isfinite(vector(points[0], "A", 102, 1, -1)).all()
    gapped = [points[0], points[1], replace(points[2], recv_ns=100 * 10**9)]
    assert fidelity(gapped, gapped)["returns"]["reference"]["count"] == 1


def test_inadequate_folds_are_errors(market):
    tiny = replace(market, probes=market.probes[:1])
    with pytest.raises(ValueError):
        fit_observed_orders(tiny, 40 * 10**9, 80 * 10**9)
    with pytest.raises(ValueError):
        fit_conditional_markouts(tiny, 40 * 10**9, 80 * 10**9)
    with pytest.raises(ValueError):
        fit_returns([], 40 * 10**9, 80 * 10**9, 10**9)


def test_fixture_pipeline_and_installed_cli(tmp_path):
    spec = FIXTURE["write_fixture"](tmp_path)
    report = run_empirical(
        tmp_path / "mbo.csv",
        spec,
        20 * 10**9,
        40 * 10**9,
        reference_bbo=tmp_path / "reference.csv",
        probe_stride=1,
        generated_seconds=3,
        generated_seeds=(7,),
    )
    assert report["quality_gate_passed"] and not report["book_reference"]["examples"]
    assert report["specification"]["evidence_kind"] == "synthetic_fixture"
    assert len(report["replay"]["rows"]["test"]) == 6
    assert report["measured_performance"]["file_work"]["records_per_second"] > 0
    assert report["measured_performance"]["single_row_inference_ns"]["99"] > 0
    for mode, value in report["replay"]["validation_selection"].items():
        candidates = report["replay"]["rows"]["validation"]
        assert candidates[value["selected"]]["marked_pnl_cents"] == max(
            v["marked_pnl_cents"] for k, v in candidates.items() if k.startswith(mode + "/")
        )
    output = tmp_path / "cli.json"
    args = [
        "empirical",
        "--mbo",
        str(tmp_path / "mbo.csv"),
        "--spec",
        str(tmp_path / "feed.json"),
        "--train-end",
        "20000000000",
        "--validation-end",
        "40000000000",
        "--probe-stride",
        "1",
        "--generated-seconds",
        "3",
        "--output",
        str(output),
    ]
    main(args)
    assert json.loads(output.read_text())["provenance"]["package_source_sha256"]
    with pytest.raises(SystemExit):
        main(args)
    with pytest.raises(ValueError):
        profile_feed(tmp_path / "mbo.csv", spec, limit=0)
    empty = tmp_path / "empty.csv"
    empty.write_text((tmp_path / "mbo.csv").read_text().splitlines()[0] + "\n")
    with pytest.raises(ValueError):
        profile_feed(empty, spec)
    for kwargs in [
        dict(generated_seconds=0),
        dict(generated_seeds=()),
        dict(generated_seeds=(1, 1)),
        dict(replay_end=10**9),
    ]:
        settings = dict(probe_stride=1, generated_seconds=3) | kwargs
        with pytest.raises(ValueError):
            run_empirical(tmp_path / "mbo.csv", spec, 20 * 10**9, 40 * 10**9, **settings)


def test_clear_without_snapshot_flag_censors_live_labels():
    rows = list(FIXTURE["fixture_events"](3))
    reset = FeedEvent(100, 400_000_000, 400_000_000, "1", "R", "N", None, 0, 0, 0)
    data = collect_market(iter(rows + [reset]), (), probe_stride=1)
    assert data.audit.counts["snapshot_censored_probes"] > 0
    assert not data.audit.counts["censored_probes"]
