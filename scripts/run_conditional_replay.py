"""Execution-conditioned ES development diagnostic on the unchanged inspected tape."""

import argparse
from dataclasses import asdict
from pathlib import Path

import numpy as np

from mmrl.artifacts import read_json, source_metadata, write_json
from mmrl.empirical import collect_market
from mmrl.execution import ReplaySettings, return_signals
from mmrl.execution_value import ExecutionValueReplay, fit_observational_value
from mmrl.feed import FeedSpec, file_digest, read_mbo, reconstruct, timestamp_ns
from mmrl.forecasting import FittedModel, execution_features
from mmrl.improvement import DiagnosedReplay, QuoteControl, robust_selection

SECOND = 10**9


def run(path, spec, old, fit_end, calibration_end, validation_end, replay_end):
    if not 0 < fit_end < calibration_end < validation_end < replay_end:
        raise ValueError("Use chronological fit, calibration, validation and replay boundaries.")
    before = source_metadata()
    digest = file_digest(path)
    if digest != old["input"]["mbo_sha256"] or asdict(spec) != old["specification"]:
        raise ValueError("The historical market and specification must remain unchanged.")
    data = collect_market(
        read_mbo(path, spec),
        (fit_end, calibration_end, validation_end),
        probe_stride=50,
        full_channel=spec.full_channel,
    )
    if data.audit.counts["invalid_records"] or data.audit.counts["incomplete_final_events"]:
        raise ValueError("Invalid market events cannot enter the comparison.")
    if not data.points or replay_end > data.points[-1].recv_ns:
        raise ValueError("The replay end must be covered by the input feed.")
    model = fit_observational_value(data.probes, fit_end)
    fill_head, value_head = FittedModel.restore(model["fill"]), FittedModel.restore(model["value"])
    forecast_checks = {}
    for fold, left, right in [
        ("calibration", fit_end, calibration_end),
        ("validation", calibration_end, validation_end),
        ("test", validation_end, replay_end),
    ]:
        group = [r for r in data.probes if left <= r["start"] and r["end"] < right]
        filled = [r for r in group if r["markout_ticks"] is not None]
        p = fill_head.predict(execution_features([r["features"] for r in group]))
        y = np.array([r["target"] for r in group])
        m = value_head.predict(execution_features([r["features"] for r in filled]))
        z = np.array([r["markout_ticks"] for r in filled])
        prior = (
            sum(r["target"] for r in data.probes if r["end"] < fit_end) / model["training_orders"]
        )
        forecast_checks[fold] = dict(
            observed_orders=len(group),
            observed_fills=len(filled),
            brier=float(np.mean((p - y) ** 2)),
            prior_brier=float(np.mean((prior - y) ** 2)),
            conditional_markout_mae_ticks=float(np.mean(abs(m - z))),
            zero_markout_mae_ticks=float(np.mean(abs(z))),
        )
    signals = return_signals(
        data.points, FittedModel.restore(old["unconditional_returns"]["model"])
    )
    candidates = {f"value_w{w}_p{g}": (w, g) for w in [0.0, 0.5, 1.0] for g in [0.15, 1.0]}
    engines = {}
    for fold, left, right in [
        ("validation", calibration_end, validation_end),
        ("test", validation_end, replay_end),
    ]:
        for mode in ["trade_through", "visible_queue"]:
            for name, (weight, penalty) in candidates.items():
                settings = ReplaySettings(
                    spec.symbol,
                    spec.tick_value_cents,
                    left,
                    right,
                    decision_ns=100000000,
                    quote_stop_ns=right - 5 * SECOND,
                )
                engines[fold, mode, name] = ExecutionValueReplay(
                    settings,
                    mode,
                    model,
                    weight=weight,
                    penalty=penalty,
                )
            for scale in [0.0, 0.5, 1.0]:
                settings = ReplaySettings(
                    spec.symbol,
                    spec.tick_value_cents,
                    left,
                    right,
                    quote_stop_ns=right - 5 * SECOND,
                )
                engines[fold, mode, f"legacy_{scale}"] = DiagnosedReplay(
                    settings,
                    mode,
                    legacy_scale=scale,
                    signals=signals,
                )
            settings = ReplaySettings(
                spec.symbol,
                spec.tick_value_cents,
                left,
                right,
                decision_ns=100000000,
                quote_stop_ns=right - 5 * SECOND,
            )
            engines[fold, mode, "cadence_only"] = DiagnosedReplay(
                settings,
                mode,
                control=QuoteControl("cadence_only", 100000000, 0.15, touch=False),
            )
    print("Replaying every declared conditional-value candidate and reference", flush=True)
    for point, batch, book in reconstruct(read_mbo(path, spec), full_channel=spec.full_channel):
        for engine in engines.values():
            engine.update(point, batch, book)
        if point.recv_ns >= replay_end:
            break
    rows = {
        fold: {mode: {} for mode in ["trade_through", "visible_queue"]}
        for fold in ["validation", "test"]
    }
    for (fold, mode, name), engine in engines.items():
        rows[fold][mode][name] = engine.finish()
    compatibility = {}
    for fold in rows:
        for mode in rows[fold]:
            for scale in [0.0, 0.5, 1.0]:
                reference = old["replay"]["rows"][fold][f"{mode}/forecast={scale}"]
                current = rows[fold][mode][f"legacy_{scale}"]
                for key in [
                    "marked_pnl_cents",
                    "fees_cents",
                    "execution_edge_cents",
                    "holding_pnl_cents",
                    "filled_units",
                    "residual_inventory",
                    "maximum_drawdown_cents",
                    "inventory_unit_seconds",
                ]:
                    if reference[key] != current[key]:
                        raise AssertionError(f"Legacy result changed: {fold}/{mode}/{scale}/{key}")
                compatibility[f"{fold}/{mode}/{scale}"] = True
    selection = {}
    for mode in rows["validation"]:
        # References remain in the report but cannot masquerade as a new model.
        eligible = {name: rows["validation"][mode][name] for name in candidates}
        try:
            selection[mode] = robust_selection(eligible, minimum_quote_fraction=0.5)
        except ValueError:
            selection[mode] = dict(selected=None, scores={})
    common = set.intersection(*(set(s["scores"]) for s in selection.values()))
    scores = {n: min(s["scores"][n] for s in selection.values()) for n in sorted(common)}
    selected = max(scores, key=lambda n: scores[n]) if scores else None
    if (
        source_metadata()["package_source_sha256"] != before["package_source_sha256"]
        or file_digest(path) != digest
    ):
        raise ValueError("Source or input changed during evaluation.")
    return dict(
        provenance=before,
        input_sha256=digest,
        specification=asdict(spec),
        model=model,
        forecast_checks=forecast_checks,
        candidates=candidates,
        boundaries=dict(
            fit_end=fit_end,
            calibration_end=calibration_end,
            validation_end=validation_end,
            replay_end=replay_end,
        ),
        rows=rows,
        selection=selection,
        common_selection=dict(
            selected=selected,
            validation_worst_scores=scores,
            test={m: rows["test"][m][selected] for m in rows["test"]} if selected else {},
        ),
        legacy_compatibility=compatibility,
        empirical_promotion_approved=False,
        limitations=[
            "Reused inspected date: development diagnostics only",
            "Observed participants are not own causal execution labels",
            "Receive-clock no-impact replay, marked residuals and assumed transport",
            "Independent dates and own-order telemetry are still unavailable",
        ],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mbo", type=Path, required=True)
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--legacy-record", type=Path, required=True)
    parser.add_argument("--fit-end", type=timestamp_ns, default="2025-09-22T06:00:00Z")
    parser.add_argument("--calibration-end", type=timestamp_ns, default="2025-09-22T08:00:00Z")
    parser.add_argument("--validation-end", type=timestamp_ns, default="2025-09-22T12:00:00Z")
    parser.add_argument("--replay-end", type=timestamp_ns, default="2025-09-22T15:59:50Z")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Use a new output.")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    spec = FeedSpec(**read_json(args.spec))
    record = run(
        args.mbo,
        spec,
        read_json(args.legacy_record),
        args.fit_end,
        args.calibration_end,
        args.validation_end,
        args.replay_end,
    )
    write_json(args.output, record)


if __name__ == "__main__":
    main()
