"""Pool full fundamentals cohorts; recompute statistics from every episode."""

import argparse
import copy
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np

from mmrl.artifacts import write_json
from mmrl.benchmarks import compare_distributions, pareto_front
from mmrl.evaluation import expected_shortfall, paired_interval
from mmrl.frontier import run_frontier, summarize_comparison


def run_shard(settings):
    steps, count, start = settings
    return run_frontier(steps, count, start, lambda text: print(f"[{start}] {text}", flush=True))


def pool_frontier(reports):
    output = copy.deepcopy(reports[0])
    for part in reports[1:]:
        assert part["provenance"] == output["provenance"], "Different source environments."
        assert part["training_seeds"] == output["training_seeds"], "Different training folds."
    seeds = tuple(seed for part in reports for seed in part["test_seeds"])
    if len(set(seeds)) != len(seeds):
        raise ValueError("Overlapping evaluation shards.")
    output["test_seeds"] = seeds

    def comparison(parts):
        rows = {
            name: [r for part in parts for r in part["rows"][name]] for name in parts[0]["rows"]
        }
        return summarize_comparison(rows, seeds)

    studies = output["studies"]
    for key in ["f02", "f03", "f05", "f06", "f07", "n01"]:
        combined = comparison([part["studies"][key] for part in reports])
        studies[key].update(combined)
    for style in ["nominal", "queue_reactive", "self_exciting"]:
        target = studies["f01"]["generators"][style]
        parts = [part["studies"]["f01"]["generators"][style] for part in reports]
        for name in ["rows", "diagnostics", "spread_sample"]:
            target[name] = [row for part in parts for row in part[name]]
    nominal = studies["f01"]["generators"]["nominal"]["spread_sample"]
    for value in studies["f01"]["generators"].values():
        value["spread_distance_from_nominal"] = compare_distributions(
            nominal, value["spread_sample"]
        )
    studies["f01"]["intervention"]["rows"] = [
        row for part in reports for row in part["studies"]["f01"]["intervention"]["rows"]
    ]
    studies["f03"]["directional_reference"] = [
        row for part in reports for row in part["studies"]["f03"]["directional_reference"]
    ]
    for name in studies["f03"]["attribution"]:
        studies["f03"]["attribution"][name] = [
            row for part in reports for row in part["studies"]["f03"]["attribution"][name]
        ]
    match = studies["f03"]["exposure_match"]
    for part in reports:
        assert (
            part["studies"]["f03"]["exposure_match"]["training_exposure_scores"]
            == (match["training_exposure_scores"])
        )
    maker, reference = [
        float(np.mean([row["metrics"]["signed_inventory_unit_seconds"] for row in rows]))
        for rows in [
            studies["f03"]["rows"]["target_inventory"],
            studies["f03"]["directional_reference"],
        ]
    ]
    match.update(
        maker_signed_unit_seconds=maker,
        reference_signed_unit_seconds=reference,
        matched_within_10pct=abs(maker - reference) <= 0.1 * max(abs(maker), 0.01),
    )
    for part in reports[1:]:
        assert part["studies"]["f04"] == studies["f04"], "Different frozen numerical controls."
    front = comparison(
        [part["studies"]["f05"]["descriptive_frontier"]["evaluation"] for part in reports]
    )
    names = list(front["rows"])
    points = []
    for name in names:
        metrics = [row["metrics"] for row in front["rows"][name]]
        points.append(
            (
                float(np.mean([m["economic_pnl_cents"] for m in metrics])),
                -expected_shortfall([-m["net_pnl_cents"] for m in metrics]),
                float(np.mean([m["two_sided_service_fraction"] for m in metrics])),
                -float(np.mean([m["capital_cent_seconds"] for m in metrics])),
            )
        )
    studies["f05"]["descriptive_frontier"].update(
        evaluation=front, nondominated=[names[i] for i in pareto_front(points)]
    )
    cells = studies["f06"]["rows"]
    disclosure = [
        cells["signal_learning"][i]["metrics"]["net_pnl_cents"]
        - cells["no_signal_learning"][i]["metrics"]["net_pnl_cents"]
        - cells["signal_fixed"][i]["metrics"]["net_pnl_cents"]
        + cells["no_signal_fixed"][i]["metrics"]["net_pnl_cents"]
        for i in range(len(seeds))
    ]
    studies["f06"]["disclosure_difference_in_differences"] = paired_interval(
        disclosure, np.zeros(len(disclosure))
    )
    options = studies["f08"]
    for part in reports[1:]:
        assert part["studies"]["f08"]["training_rows"] == options["training_rows"]
        assert part["studies"]["f08"]["selected_risk_aversion"] == options["selected_risk_aversion"]
    options["test_seeds"] = [s for part in reports for s in part["studies"]["f08"]["test_seeds"]]
    for name in options["rows"]:
        options["rows"][name] = [
            row for part in reports for row in part["studies"]["f08"]["rows"][name]
        ]
    for source in studies["f09"]["transfer"]:
        for target in studies["f09"]["transfer"][source]:
            studies["f09"]["transfer"][source][target] = [
                row
                for part in reports
                for row in part["studies"]["f09"]["transfer"][source][target]
            ]
        for part in reports[1:]:
            assert part["studies"]["f09"]["selection_scores"] == studies["f09"]["selection_scores"]
    output["execution"] = {
        "workers": len(reports),
        "aggregation": "all paired rows, no shard selection",
    }
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=500)
    parser.add_argument("--episodes", type=int, default=100)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--seed-start", type=int, default=920000)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or not 1 <= args.workers <= args.episodes // 2:
        parser.error("Choose new output and at least two episodes per worker.")
    chunks = np.array_split(
        np.arange(args.seed_start, args.seed_start + args.episodes), args.workers
    )
    shards = {}
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        futures = {
            executor.submit(run_shard, (args.steps, len(chunk), int(chunk[0]))): int(chunk[0])
            for chunk in chunks
        }
        for future in as_completed(futures):
            shards[futures[future]] = future.result()
    result = pool_frontier([shards[key] for key in sorted(shards)])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.output, result)
    print(args.output)


if __name__ == "__main__":
    main()
