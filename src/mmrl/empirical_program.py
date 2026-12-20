"""One reproducible real-feed assessment; raw licensed rows stay outside reports."""

import platform
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from time import perf_counter, perf_counter_ns
from typing import Any

import numpy as np

from mmrl.artifacts import source_metadata
from mmrl.empirical import (
    collect_market,
    fidelity,
    fit_conditional_markouts,
    fit_event_rates,
    fit_observed_orders,
    fit_returns,
    generated_events,
)
from mmrl.execution import PassiveReplay, ReplaySettings, return_signals
from mmrl.feed import FeedAudit, FeedSpec, compare_bbo, file_digest, read_bbo, read_mbo, reconstruct
from mmrl.forecasting import FittedModel


def profile_feed(path: Path, spec: FeedSpec, *, limit: int = 10000) -> dict[str, Any]:
    """Measure local CSV/decompression/reconstruction work, including Python overhead."""
    if limit < 1:
        raise ValueError("Profile limit must be positive.")
    iterator = reconstruct(read_mbo(path, spec), full_channel=spec.full_channel)
    audit: list[int] = []
    records = 0
    start = perf_counter()
    for _ in range(limit):
        begin = perf_counter_ns()
        item = next(iterator, None)
        elapsed = perf_counter_ns() - begin
        if item is None:
            break
        records += len(item[1])
        audit.append(elapsed)
    seconds = perf_counter() - start
    if not audit:
        raise ValueError("No complete events to profile.")
    return dict(
        records=records,
        atomic_events=len(audit),
        elapsed_seconds=seconds,
        records_per_second=records / seconds,
        atomic_event_work_ns={str(q): float(np.percentile(audit, q)) for q in [50, 95, 99, 99.9]},
        environment=dict(python=platform.python_version(), machine=platform.machine()),
        boundary=(
            "Local file throughput and per-next() work; not wire/gateway "
            "latency. Includes initial snapshot."
        ),
    )


def run_empirical(
    path: Path,
    spec: FeedSpec,
    train_end: int,
    validation_end: int,
    *,
    reference_bbo: Path | None = None,
    probe_stride: int = 50,
    sample_ns: int = 1_000_000_000,
    horizon_ns: int = 100_000_000,
    generated_seconds: int = 60,
    generated_seeds: tuple[int, ...] = (2500000, 2500001, 2500002),
    replay_end: int | None = None,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    if not 0 < train_end < validation_end or generated_seconds < 3 or not generated_seeds:
        raise ValueError(
            "Declare positive chronological boundaries and a nonempty generation cohort."
        )
    if len(set(generated_seeds)) != len(generated_seeds):
        raise ValueError("Generation seeds must be distinct.")
    notify = progress or (lambda _: None)
    notify("Reconstructing and collecting mature observational labels")
    started = perf_counter()
    dataset = collect_market(
        read_mbo(path, spec),
        (train_end, validation_end),
        sample_ns=sample_ns,
        probe_stride=probe_stride,
        horizon_ns=horizon_ns,
        full_channel=spec.full_channel,
    )
    collection_seconds = perf_counter() - started
    quality_ok = not any(
        dataset.audit.counts[k] for k in ["invalid_records", "incomplete_final_events"]
    )
    if not quality_ok:
        raise ValueError(f"Feed integrity failed: {dataset.audit.errors}")
    notify("Fitting train-only heads and the event-rate baseline")
    fills = fit_observed_orders(dataset, train_end, validation_end)
    markouts = fit_conditional_markouts(dataset, train_end, validation_end)
    returns = fit_returns(dataset.points, train_end, validation_end, sample_ns)
    profile = fit_event_rates(dataset, train_end)
    signals = return_signals(dataset.points, FittedModel.restore(returns["model"]))
    end = replay_end if replay_end is not None else dataset.points[-1].recv_ns
    if end <= validation_end or end > dataset.points[-1].recv_ns:
        raise ValueError("Replay end must follow validation and be covered by the feed.")
    notify("Comparing historical quote policies under both declared fill assumptions")
    engines: dict[tuple[str, str, float], PassiveReplay] = {}
    for fold, left, right in [
        ("validation", train_end, validation_end),
        ("test", validation_end, end),
    ]:
        settings = ReplaySettings(
            spec.symbol,
            spec.tick_value_cents,
            left,
            right,
            decision_ns=sample_ns,
            forecast_horizon_ns=sample_ns,
            quote_stop_ns=max(left, right - 5 * sample_ns),
        )
        for mode in ["trade_through", "visible_queue"]:
            for scale in [0.0, 0.5, 1.0]:
                engines[fold, mode, scale] = PassiveReplay(settings, mode, scale, signals)
    replay_audit = FeedAudit()
    for point, batch, book in reconstruct(
        read_mbo(path, spec), full_channel=spec.full_channel, audit=replay_audit
    ):
        for engine in engines.values():
            engine.update(point, batch, book)
        if point.recv_ns >= end:
            break
    rows: dict[str, dict[str, Any]] = {"validation": {}, "test": {}}
    selections = {}
    for mode in ["trade_through", "visible_queue"]:
        for scale in [0.0, 0.5, 1.0]:
            key = f"{mode}/forecast={scale}"
            for fold in rows:
                result = engines[fold, mode, scale].finish()
                units = result["filled_units"]
                gross = result["marked_pnl_cents"] + result["fees_cents"]
                result["break_even_fee_cents_per_unit"] = gross / units if units else None
                result["fixed_fill_fee_sensitivity"] = {
                    str(fee): gross - fee * units for fee in [0, 100, 250, 500]
                }
                rows[fold][key] = result
        # Fixed grid, validation only; retain all evaluation policies, even losers.
        keys = [f"{mode}/forecast={s}" for s in [0.0, 0.5, 1.0]]
        selected = max(keys, key=lambda k: rows["validation"][k]["marked_pnl_cents"])
        selections[mode] = dict(
            selected=selected,
            validation_objective="Marked P&L after assumed fees",
            test=rows["test"][selected],
        )
    notify("Testing generated paths against matched-length held-out clock samples")
    per_path = max(1, int(generated_seconds * 1e9 // sample_ns) - 1)
    real_test = [p for p in dataset.points if p.recv_ns >= validation_end]
    real_validation = [p for p in dataset.points if train_end <= p.recv_ns < validation_end]
    required = per_path * len(generated_seeds)
    if min(len(real_test), len(real_validation)) < required:
        raise ValueError("Held-out folds do not cover the predeclared fidelity cohort.")
    generated = []
    gen_audits = []
    for index, seed in enumerate(generated_seeds):
        made = collect_market(
            generated_events(profile, seed, generated_seconds * 10**9, max_events=500000),
            (),
            sample_ns=sample_ns,
            probe_stride=10**9,
        )
        observed = real_test[index * per_path : (index + 1) * per_path]
        if len(made.points) < per_path:
            raise ValueError("Generator exhausted its event budget before the matched horizon.")
        generated.append(dict(seed=seed, metrics=fidelity(observed, made.points[:per_path])))
        gen_audits.append(dict(made.audit.counts))
    reference = None
    if reference_bbo is not None:
        notify("Joining reconstruction to the independent provider BBO reference")
        reference = compare_bbo(
            (
                p
                for p, _, _ in reconstruct(
                    read_mbo(path, spec), full_channel=spec.full_channel, depth=1
                )
            ),
            read_bbo(reference_bbo, spec),
        )
        quality_ok &= (
            reference["counts"].get("mismatched", 0) == 0
            and reference["counts"].get("compared", 0) > 0
        )
    notify("Measuring local parsing/reconstruction and single-row model inference")
    model = FittedModel.restore(fills["model"])
    features = [r["features"] for r in dataset.probes[:1000]]
    timings = []
    for feature in features:
        start = perf_counter_ns()
        model.predict(feature)
        timings.append(perf_counter_ns() - start)
    return dict(
        provenance=source_metadata(),
        specification=asdict(spec),
        input=dict(
            mbo_sha256=file_digest(path),
            reference_sha256=file_digest(reference_bbo) if reference_bbo else None,
        ),
        protocol=dict(
            train_end=train_end,
            validation_end=validation_end,
            replay_end=end,
            sample_ns=sample_ns,
            probe_stride=probe_stride,
            label_horizon_ns=horizon_ns,
            generation_seconds=generated_seconds,
            generation_seeds=generated_seeds,
            fidelity_clock_points_per_path=per_path,
            selection=(
                "Forecast scale fixed grid [0, .5, 1], validation marked P&L "
                "within each fill scenario"
            ),
        ),
        audit=dict(counts=dict(dataset.audit.counts), errors=dataset.audit.errors),
        quality_gate_passed=quality_ok,
        book_reference=reference,
        clocks=dict(
            train=sum(p.recv_ns < train_end for p in dataset.points),
            validation=len(real_validation),
            test=len(real_test),
        ),
        observational_fills=fills,
        conditional_markouts=markouts,
        unconditional_returns=returns,
        fitted_generator=profile,
        fidelity=dict(
            generated_vs_heldout=generated,
            validation_vs_test=fidelity(real_test[:required], real_validation[:required]),
            generated_audits=gen_audits,
            boundary=(
                "Clock distributions and imbalance-conditioned spreads; no causal "
                "impact or complete LOB-Bench certification."
            ),
        ),
        event_diagnostics=[w.record() for w in dataset.windows],
        replay=dict(
            rows=rows,
            validation_selection=selections,
            assumptions={
                fold: asdict(engines[fold, "trade_through", 0.0].settings) for fold in rows
            },
            boundary=(
                "No market response; unit passive FIFO scenarios, not actual own "
                "executions. Fees and margin are assumed."
            ),
        ),
        measured_performance=dict(
            collection_seconds=collection_seconds,
            capture_delay_ns={
                str(q): float(np.percentile(dataset.capture_delay_ns, q))
                for q in [50, 95, 99, 99.9]
            }
            if dataset.capture_delay_ns
            else None,
            capture_delay_sample_count=len(dataset.capture_delay_ns),
            capture_delay_scope=(
                "Seeded reservoir of valid provider event-to-receive differences; "
                "clock quality and provider transport included, not our gateway latency."
            ),
            file_work=profile_feed(path, spec),
            single_row_inference_ns={
                str(q): float(np.percentile(timings, q)) for q in [50, 95, 99, 99.9]
            },
        ),
        remaining_evidence=[
            "Independent days, contracts, regimes and licensed market depth including NQ",
            "Own timestamped predictions, order acknowledgements, fills and cancels",
            "Causal market-response validation and venue-specific implied/matching mechanisms",
            "Measured live transport, operational controls and net returns on actual capital",
        ],
        conclusion=(
            "Empirical research baseline; no institutional parity, live "
            "profitability or near-1:1 counterfactual simulation claim."
        ),
    )
