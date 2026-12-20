"""Measure warm-cache quote computation on declared static public-book states."""

import argparse
from pathlib import Path
from time import perf_counter_ns

import numpy as np

from mmrl.artifacts import read_json, source_metadata, write_json
from mmrl.control import OptimalQuoter
from mmrl.core import Snapshot
from mmrl.execution_value import VolatilityRiskQuoter
from mmrl.forecasting import CausalFeatures, Forecasts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("studies/v07_development.json.gz"))
    parser.add_argument("--repeats", type=int, default=5000)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.repeats < 100 or args.output.exists():
        parser.error("Use at least 100 calls and a new output.")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    record = read_json(args.input)
    if record["provenance"]["package_source_sha256"] != source_metadata()["package_source_sha256"]:
        parser.error("Use the frozen package source.")
    name = record["selection"]["selected"]
    recipe = record["models"][name]
    actor = VolatilityRiskQuoter if recipe["quoter_kind"] == "volatility" else OptimalQuoter
    quoter = actor(Forecasts.restore(recipe["forecasts"]), **recipe["quoter"])
    states = []
    for bid_size, ask_size in [(10, 30), (20, 20), (30, 10)]:
        for inventory in [-2, 0, 2]:
            features = CausalFeatures(variance_rate=25)
            features.update(Snapshot("A", 0, ((9999, bid_size),), ((10001, ask_size),)), 0)
            states.append((features, inventory))
    timings = []
    for index in range(args.repeats + 100):
        features, inventory = states[index % len(states)]
        begin = perf_counter_ns()
        quoter.choose(features, 0, inventory, 12, 1, 0, 0.002)
        elapsed = perf_counter_ns() - begin
        if index >= 100:
            timings.append(elapsed)
    result = dict(
        provenance=source_metadata(),
        selected=name,
        warmup_calls=100,
        measured_calls=len(timings),
        static_states=len(states),
        quote_compute_ns={str(q): float(np.percentile(timings, q)) for q in [50, 95, 99, 99.9]},
        maximum_ns=max(timings),
        mean_ns=float(np.mean(timings)),
        boundary=(
            "Warm-cache local Python quote computation; excludes feed parsing, gateway, "
            "reports, matching and production load."
        ),
    )
    write_json(args.output, result)
    print(result["quote_compute_ns"])


if __name__ == "__main__":
    main()
