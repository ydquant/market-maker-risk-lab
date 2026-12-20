"""Restore a frozen controller and reproduce every metric of one holdout session."""

import argparse
from dataclasses import replace
from pathlib import Path

from mmrl.artifacts import read_json, source_metadata, write_run
from mmrl.control import OptimalQuoter
from mmrl.execution_value import VolatilityRiskQuoter
from mmrl.forecasting import Forecasts
from mmrl.simulation import Config, Simulation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--regime", default="ordinary")
    parser.add_argument("--policy")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    record = read_json(args.input)
    if record["provenance"]["package_source_sha256"] != source_metadata()["package_source_sha256"]:
        parser.error("Restore the exact recorded package source before replaying.")
    if record.get("test_not_opened"):
        parser.error("This record has no opened holdout.")
    name = args.policy or record["validation"]["selected"]
    rows = record["rows"][args.regime][name]
    seed = args.seed if args.seed is not None else rows[0]["seed"]
    row = next((r for r in rows if r["seed"] == seed), None)
    if row is None:
        parser.error("That seed is not in the saved cohort.")
    spec = record["models"][name]
    model = None if spec["forecasts"] is None else Forecasts.restore(spec["forecasts"])
    actor = VolatilityRiskQuoter if spec.get("quoter_kind") == "volatility" else OptimalQuoter
    result = Simulation(Config(**row["config"]), actor(model, **spec["quoter"])).run()
    expected = {k: v for k, v in row.items() if k not in {"seed", "config"}}
    if result.metrics != expected:
        differences = {k: [expected[k], v] for k, v in result.metrics.items() if expected[k] != v}
        raise ValueError(f"Frozen metrics differ: {differences}")
    result = replace(result, models=result.models | {"controller_spec": spec})
    write_run(result, args.output)
    print(f"Reproduced {args.regime}/{name}/{seed}; all metrics match exactly.")


if __name__ == "__main__":
    main()
