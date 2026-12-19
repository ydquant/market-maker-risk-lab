"""Run independent evaluation cohorts in processes, then pool paired episode statistics.

Each worker fits the same frozen training cohort. Pooling recomputes intervals and
ES from all rows; it never averages shard confidence limits or selects winners.
The ordinary ``mmrl research`` command runs the identical protocol serially.
"""

import argparse
import copy
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np

from mmrl.artifacts import write_json
from mmrl.evaluation import expected_shortfall, paired_interval
from mmrl.program import run_program


def run_shard(settings):
    start, count, steps, training = settings
    return run_program(
        steps,
        training,
        count,
        progress=lambda message: print(f"[{start}] {message}", flush=True),
        test_seed_start=start,
    )


def pool_reports(reports):
    result = copy.deepcopy(reports[0])
    for report in reports[1:]:
        for key in ["provenance", "training_seeds", "validation_seeds", "calibration"]:
            if report[key] != result[key]:
                raise ValueError(f"Shard mismatch: {key}")
    result["test_seeds"] = [seed for report in reports for seed in report["test_seeds"]]
    if len(set(result["test_seeds"])) != len(result["test_seeds"]):
        raise ValueError("Evaluation shards overlap.")

    def comparison(target, parts):
        for role in ["baseline", "candidate"]:
            target["rows"][role] = [row for part in parts for row in part["rows"][role]]
            target[role + "_es_975_cents"] = expected_shortfall(
                -np.array([row["net_pnl_cents"] for row in target["rows"][role]])
            )
            if any(part["models"][role] != target["models"][role] for part in parts):
                raise ValueError("A model changed between evaluation shards.")
        a, b = [
            [row["net_pnl_cents"] for row in target["rows"][role]]
            for role in ["candidate", "baseline"]
        ]
        mean, low, high = paired_interval(a, b)
        target["mean_difference_cents"] = mean
        target["paired_95_interval_cents"] = [low, high]

    for name, study in result["studies"].items():
        if "rows" in study:
            comparison(study, [report["studies"][name] for report in reports])
        elif name == "r02":
            for coupling in ["coupled", "shifted_coupling"]:
                comparison(
                    study[coupling], [report["studies"][name][coupling] for report in reports]
                )
    for name, study in result["regime_matrix"].items():
        comparison(study, [report["regime_matrix"][name] for report in reports])
    for name, study in result["interactions"].items():
        parts = [report["interactions"][name] for report in reports]
        for i, cell in enumerate(study["cells"]):
            cell["rows"] = [row for part in parts for row in part["cells"][i]["rows"]]
        effects = np.array([v for part in parts for v in part["per_seed"]])
        mean, low, high = paired_interval(effects, np.zeros(len(effects)))
        study["per_seed"] = effects.tolist()
        study["mean_interaction_cents"] = mean
        study["paired_95_interval"] = [low, high]
    result["execution"] = {"workers": len(reports), "aggregation": "pooled paired episode rows"}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=1000)
    parser.add_argument("--train-episodes", type=int, default=16)
    parser.add_argument("--test-episodes", type=int, default=100)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--seed-start", type=int, default=90000)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or not 1 <= args.workers <= args.test_episodes // 2:
        parser.error("Choose a new output and at least two evaluation episodes per worker.")
    chunks = np.array_split(
        np.arange(args.seed_start, args.seed_start + args.test_episodes), args.workers
    )
    settings = [(int(c[0]), len(c), args.steps, args.train_episodes) for c in chunks]
    shards = {}
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        futures = {executor.submit(run_shard, setting): setting[0] for setting in settings}
        for future in as_completed(futures):
            shards[futures[future]] = future.result()
    result = pool_reports([shards[key] for key in sorted(shards)])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.output, result)
    print(args.output, flush=True)


if __name__ == "__main__":
    main()
