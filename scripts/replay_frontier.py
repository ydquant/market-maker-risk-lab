"""Reproduce a frozen fundamentals trading row, including nonlinear options."""

import argparse
from pathlib import Path

from mmrl.artifacts import read_json, source_metadata, write_run
from mmrl.control import OptimalQuoter
from mmrl.derivatives import OptionContract, OptionsSettings, OptionsSimulation
from mmrl.forecasting import Forecasts
from mmrl.integrated import ResearchControls
from mmrl.simulation import Config, Simulation

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("--study", default="f02")
parser.add_argument("--policy", default="continued_market")
parser.add_argument("--seed", type=int)
parser.add_argument("--output", type=Path, required=True)
args = parser.parse_args()
report = read_json(args.input)
if report["provenance"]["package_source_sha256"] != source_metadata()["package_source_sha256"]:
    raise SystemExit("Package source differs; use the recorded source revision.")
study = report["studies"].get(args.study, {})
rows = study.get("rows", {}).get(args.policy, [])
if not rows:
    raise SystemExit("Choose a study and policy with saved trading rows.")
saved = (
    rows[0]
    if args.seed is None
    else next((r for r in rows if r["config"]["seed"] == args.seed), None)
)
if saved is None:
    raise SystemExit("Seed is outside the saved cohort.")
config = Config(**saved["config"])
models = saved["models"]
if "options" in models:
    result = OptionsSimulation(
        config,
        tuple(OptionContract(**c) for c in models["options"]["contracts"]),
        OptionsSettings(**models["options"]["settings"]),
    ).run()
else:
    forecasts = None if models["forecasts"] is None else Forecasts.restore(models["forecasts"])
    result = Simulation(
        config,
        OptimalQuoter(forecasts, **models["quoter"]),
        ResearchControls.restore(models["research"]),
    ).run()
if result.metrics != saved["metrics"]:
    differences = [
        (k, v, saved["metrics"].get(k))
        for k, v in result.metrics.items()
        if v != saved["metrics"].get(k)
    ]
    raise SystemExit(f"Metric mismatch: {differences}")
write_run(result, args.output)
print(f"Reproduced {args.study}/{args.policy}/{config.seed}; every metric agrees.")
