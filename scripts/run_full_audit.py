"""Partition independent audit seeds, then pool exact per-episode attributions."""

import argparse
import copy
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np

from mmrl.artifacts import write_json
from mmrl.economics import run_economic_audit
from mmrl.evaluation import paired_interval


def run_shard(settings):
    seeds, steps = settings
    return run_economic_audit(
        tuple(seeds), steps, lambda message: print(f"[{seeds[0]}] {message}", flush=True)
    )


def pool_audits(reports):
    result = copy.deepcopy(reports[0])
    for report in reports[1:]:
        for key in ["provenance", "steps", "factors", "base_config", "oracles"]:
            if report[key] != result[key]:
                raise ValueError(f"Audit shard mismatch: {key}")
    result["seeds"] = [seed for report in reports for seed in report["seeds"]]
    if len(set(result["seeds"])) != len(result["seeds"]):
        raise ValueError("Audit shards overlap.")
    for i, cell in enumerate(result["factorial"]):
        if any(report["factorial"][i]["switches"] != cell["switches"] for report in reports):
            raise ValueError("Factorial cells differ.")
        cell["rows"] = [row for report in reports for row in report["factorial"][i]["rows"]]
    for i, effect in enumerate(result["shapley_effects"]):
        values = np.array(
            [v for report in reports for v in report["shapley_effects"][i]["per_seed"]]
        )
        mean, low, high = paired_interval(values, np.zeros(len(values)))
        effect.update(
            per_seed=values.tolist(), pnl_effect_cents=mean, paired_95_interval=[low, high]
        )
    for name, case in result["structural"].items():
        if any(report["structural"][name]["config"] != case["config"] for report in reports):
            raise ValueError("Structural configurations differ.")
        case["rows"] = [row for report in reports for row in report["structural"][name]["rows"]]
    delta = np.array(
        [
            a["net_pnl_cents"] - b["net_pnl_cents"]
            for a, b in zip(
                result["factorial"][-1]["rows"], result["factorial"][0]["rows"], strict=True
            )
        ]
    )
    total = sum(np.asarray(effect["per_seed"]) for effect in result["shapley_effects"])
    if not np.allclose(total, delta):
        raise ValueError("Pooled attribution does not reconcile.")
    result["execution"] = {"workers": len(reports), "aggregation": "pooled paired episode rows"}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=1000)
    parser.add_argument("--seeds", type=int, default=32)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or not 1 <= args.workers <= args.seeds // 2:
        parser.error("Choose a new output and at least two seeds per worker.")
    chunks = [
        c.tolist() for c in np.array_split(np.arange(60000, 60000 + args.seeds), args.workers)
    ]
    shards = {}
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        futures = {executor.submit(run_shard, (seeds, args.steps)): seeds[0] for seeds in chunks}
        for future in as_completed(futures):
            shards[futures[future]] = future.result()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.output, pool_audits([shards[key] for key in sorted(shards)]))
    print(args.output, flush=True)


if __name__ == "__main__":
    main()
