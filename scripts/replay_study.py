"""Reproduce one saved trading row with its frozen models, without refitting."""

import argparse
from pathlib import Path

from mmrl.artifacts import read_json, source_metadata, write_run
from mmrl.control import OptimalQuoter
from mmrl.forecasting import Forecasts
from mmrl.integrated import ResearchControls
from mmrl.simulation import Config, Simulation

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("--study", default="e02")
parser.add_argument("--role", choices=["baseline", "candidate"], default="candidate")
parser.add_argument("--seed", type=int)
parser.add_argument("--output", type=Path, required=True)
args = parser.parse_args()
programme = read_json(args.input)
study = programme["studies"].get(args.study, {})
if "rows" not in study or args.role not in study.get("models", {}):
    raise SystemExit("Choose a trading study with saved per-policy models and rows.")
if args.seed is None:
    args.seed = study["rows"][args.role][0]["seed"]
row = next((r for r in study["rows"][args.role] if r["seed"] == args.seed), None)
if row is None:
    raise SystemExit("That seed is not in the saved cohort.")
if programme["provenance"]["package_source_sha256"] != source_metadata()["package_source_sha256"]:
    raise SystemExit("Package source differs from this study. Use its recorded source revision.")
settings = dict(row["config"])
settings["symbols"] = tuple(settings["symbols"])
saved = study["models"][args.role]
forecasts = None if saved["forecasts"] is None else Forecasts.restore(saved["forecasts"])
result = Simulation(
    Config(**settings),
    OptimalQuoter(forecasts, **saved["quoter"]),
    ResearchControls.restore(saved["research"]) if "research" in saved else None,
).run()
expected = {k: v for k, v in row.items() if k not in {"seed", "config"}}
if result.metrics != expected:
    differences = {k: [expected[k], v] for k, v in result.metrics.items() if v != expected[k]}
    raise SystemExit(f"Saved metrics differ: {differences}")
write_run(result, args.output)
print(f"Reproduced {args.study} / {args.role} / {args.seed}; metrics match exactly.")
