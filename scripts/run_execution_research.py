"""Develop a fixed model menu, then evaluate one frozen choice on new session seeds."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np

from mmrl.artifacts import read_json, source_metadata, write_json
from mmrl.control import OptimalQuoter
from mmrl.economics import baseline_config
from mmrl.execution_value import VolatilityRiskQuoter, fit_execution_heads, shrink_markout
from mmrl.feed import file_digest
from mmrl.forecasting import Forecasts
from mmrl.policy_validation import select_development, validate_frozen
from mmrl.simulation import STEP_NS, Simulation
from mmrl.training import calibrate, label_probes, probe_config

REGIMES = {
    "ordinary": dict(market_family="clustered"),
    "stressed": dict(market_family="clustered", stress=True),
    "jump": dict(market_family="jump", generator_style="self_exciting"),
    "thin": dict(market_family="thin", generator_style="queue_reactive", stress=True),
}
MENU = {
    f"aligned_w{weight}_r{risk}": dict(weight=weight, risk_aversion=risk)
    for weight in [0.0, 0.5, 1.0]
    for risk in [0.01, 0.03, 0.1]
}
MENU.update(
    {
        f"volatility_w{weight}_a{scale}": dict(weight=weight, anchor_scale=scale)
        for weight in [0.0, 0.5, 1.0]
        for scale in [0.5, 1.0, 2.0]
    }
)
MENU.update(
    {"deployment_" + name: dict(spec, deployment=True) for name, spec in list(MENU.items())}
)


def write_research_record(path, record):
    """Keep scientific scalar types at the JSON boundary, without changing their values."""

    def scalar(value):
        if isinstance(value, np.generic):
            return value.item()
        raise TypeError(f"Unsupported research value: {type(value).__name__}")

    native = json.loads(json.dumps(record, default=scalar, allow_nan=False))
    write_json(path, native)


def episode(task):
    name, spec, regime, seed, steps = task
    model = None if spec["forecasts"] is None else Forecasts.restore(spec["forecasts"])
    cfg = replace(baseline_config(steps), seed=seed, policy=spec["policy"], **REGIMES[regime])
    quoter_class = (
        VolatilityRiskQuoter if spec.get("quoter_kind") == "volatility" else OptimalQuoter
    )
    result = Simulation(cfg, quoter_class(model, **spec["quoter"])).run()
    return regime, name, dict(seed=seed, config=asdict(cfg), **result.metrics)


def evaluate(models, seeds, steps, workers):
    tasks = [
        (name, spec, regime, seed, steps)
        for regime in REGIMES
        for name, spec in models.items()
        for seed in seeds
    ]
    rows = {r: {n: [] for n in models} for r in REGIMES}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for index, (regime, name, row) in enumerate(pool.map(episode, tasks, chunksize=4)):
            rows[regime][name].append(row)
            if index % 100 == 0:
                print(f"Completed {index + 1}/{len(tasks)} episodes", flush=True)
    return rows


def develop(steps, count, workers):
    rows = []
    stride = (steps + 1000) * STEP_NS
    seeds = tuple(range(3000000, 3000024))
    for session, seed in enumerate(seeds):
        family = ("clustered", "jump", "thin")[session // 8]
        sim = Simulation(replace(probe_config(seed, steps, family), stress=session % 2 == 1))
        result = sim.run()
        for row in label_probes(sim, result, 20):
            rows.append(
                row | dict(start=row["start"] + session * stride, end=sim.now + session * stride)
            )
    cutoff = len(seeds) * stride
    aligned = fit_execution_heads(rows, cutoff)
    filled = [r for r in rows if r["markout"] is not None]
    linear = fit_execution_heads(rows, cutoff, feature_map="identity")
    original = calibrate(tuple(range(30000, 30016)), steps).forecasts
    deployment_rows = []
    for session, seed in enumerate(seeds):
        family = ("clustered", "jump", "thin")[session // 8]
        for offset, policy in enumerate(["baseline", "probe"]):
            cfg = replace(
                baseline_config(steps),
                seed=seed,
                market_family=family,
                stress=session % 2 == 1,
                policy=policy,
                quote_interval=5 if policy == "probe" else 10,
            )
            sim = Simulation(cfg)
            result = sim.run()
            for row in label_probes(sim, result, 20):
                shift = (2 * session + offset) * stride
                deployment_rows.append(row | dict(start=row["start"] + shift, end=sim.now + shift))
    deployment_cutoff = 2 * len(seeds) * stride
    deployment_model = fit_execution_heads(deployment_rows, deployment_cutoff)
    deployment_filled = [r for r in deployment_rows if r["markout"] is not None]
    deployment_linear = fit_execution_heads(
        deployment_rows, deployment_cutoff, feature_map="identity"
    )
    models = {
        "competitive": dict(policy="baseline", forecasts=None, quoter={}),
        "original_fitted": dict(policy="optimal", forecasts=original.record(), quoter={}),
        "linear_same_data": dict(policy="optimal", forecasts=linear.record(), quoter={}),
        "linear_deployment_data": dict(
            policy="optimal", forecasts=deployment_linear.record(), quoter={}
        ),
    }
    for name, spec in MENU.items():
        fit_rows = deployment_rows if spec.get("deployment") else rows
        forecast = deployment_model if spec.get("deployment") else aligned
        if "anchor_scale" in spec:
            positive_volatility = [r["features"][5] for r in fit_rows if r["features"][5] > 0]
            anchor = float(np.median(positive_volatility)) * spec["anchor_scale"]
            options = dict(volatility_anchor=anchor)
            kind = "volatility"
        else:
            options = dict(risk_aversion=spec["risk_aversion"])
            kind = "constant"
        models[name] = dict(
            policy="optimal",
            forecasts=shrink_markout(forecast, spec["weight"]).record(),
            quoter=options,
            quoter_kind=kind,
        )
    validation_seeds = list(range(3020000, 3020000 + count))
    development = evaluate(models, validation_seeds, steps, workers)
    return dict(
        provenance=source_metadata(),
        training_seeds=list(seeds),
        original_training_seeds=list(range(30000, 30016)),
        development_seeds=validation_seeds,
        holdout_seeds=list(range(3100000, 3101000)),
        steps=steps,
        training_orders=len(rows),
        training_fills=len(filled),
        deployment_training_orders=len(deployment_rows),
        deployment_training_fills=len(deployment_filled),
        deployment_training_episodes=48,
        models=models,
        regimes=REGIMES,
        menu=MENU,
        rows=development,
        selection=select_development(development, list(MENU)),
        target="Conditional signed future midpoint change from decision midpoint; edge separate.",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["develop", "test"])
    parser.add_argument("--frozen", type=Path)
    parser.add_argument("--steps", type=int, default=1000)
    parser.add_argument("--development-episodes", type=int, default=24)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or args.steps <= 40 or args.workers < 1:
        parser.error("Use a new output, positive workers and complete label horizons.")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    before = source_metadata()
    if args.stage == "develop":
        if not 2 <= args.development_episodes <= 100:
            parser.error("Use 2–100 development sessions.")
        record = develop(args.steps, args.development_episodes, args.workers)
    else:
        if args.frozen is None:
            parser.error("Test requires the precommitted frozen development record.")
        frozen_digest = file_digest(args.frozen)
        frozen = read_json(args.frozen)
        if frozen["provenance"]["package_source_sha256"] != before["package_source_sha256"]:
            parser.error("The package differs from the frozen development source.")
        selected = frozen["selection"]["selected"]
        if (
            frozen["holdout_seeds"] != list(range(3100000, 3101000))
            or frozen["steps"] != 1000
            or frozen["development_seeds"] != list(range(3020000, 3020024))
            or frozen["training_seeds"] != list(range(3000000, 3000024))
            or frozen["original_training_seeds"] != list(range(30000, 30016))
            or frozen["regimes"] != REGIMES
            or frozen["menu"] != MENU
            or set(frozen["holdout_seeds"])
            & (
                set(frozen["training_seeds"])
                | set(frozen["development_seeds"])
                | set(frozen["original_training_seeds"])
            )
            or (selected is not None and selected not in MENU)
            or frozen["selection"] != select_development(frozen["rows"], list(MENU))
        ):
            parser.error("The frozen protocol, cohorts or selection are invalid.")
        if selected is None:
            record = dict(
                provenance=before,
                frozen_selection=frozen["selection"],
                promotion_approved=False,
                test_not_opened=True,
            )
        else:
            keep = [
                "competitive",
                "original_fitted",
                "linear_same_data",
                "linear_deployment_data",
                selected,
            ]
            models = {n: frozen["models"][n] for n in keep}
            rows = evaluate(models, frozen["holdout_seeds"], frozen["steps"], args.workers)
            record = dict(
                provenance=before,
                frozen_selection=frozen["selection"],
                models=models,
                rows=rows,
                holdout_seeds=frozen["holdout_seeds"],
                frozen_development_sha256=frozen_digest,
            )
            if (
                source_metadata()["package_source_sha256"] != before["package_source_sha256"]
                or file_digest(args.frozen) != frozen_digest
            ):
                raise ValueError("Package source or frozen input changed during evaluation.")
            checkpoint = args.output.with_name(args.output.stem + "-episodes.json.gz")
            write_research_record(checkpoint, record)
            print(f"Saved complete episode checkpoint: {checkpoint}", flush=True)
            record["validation"] = validate_frozen(rows, selected)
        if file_digest(args.frozen) != frozen_digest:
            raise ValueError("The frozen development record changed during evaluation.")
    if source_metadata()["package_source_sha256"] != before["package_source_sha256"]:
        raise ValueError("Package source changed during the recorded run.")
    write_research_record(args.output, record)
    print(args.output, flush=True)


if __name__ == "__main__":
    main()
