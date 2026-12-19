"""Reproduce one saved trading row with its frozen models, without refitting."""

import argparse
import json
from pathlib import Path

from mmrl.artifacts import source_metadata, write_run
from mmrl.control import OptimalQuoter
from mmrl.forecasting import Forecasts
from mmrl.simulation import Config, Simulation

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("--study", default="e02")
parser.add_argument("--role", choices=["baseline", "candidate"], default="candidate")
parser.add_argument("--seed", type=int, default=1000)
parser.add_argument("--output", type=Path, required=True)
args = parser.parse_args()
programme = json.loads(args.input.read_text())
study = programme["studies"].get(args.study, {})
if "rows" not in study or args.role not in study.get("models", {}):
    raise SystemExit("Choose a trading study with saved per-policy models and rows.")
row = next((r for r in study["rows"][args.role] if r["seed"] == args.seed), None)
if row is None:
    raise SystemExit("That seed is not in the saved cohort.")
if programme["provenance"]["package_source_sha256"] != source_metadata()["package_source_sha256"]:
    raise SystemExit("Package source differs from this study. Use its recorded source revision.")
settings = dict(row["config"])
settings["symbols"] = tuple(settings["symbols"])
saved = study["models"][args.role]
forecasts = None if saved["forecasts"] is None else Forecasts.restore(saved["forecasts"])
result = Simulation(Config(**settings), OptimalQuoter(forecasts, **saved["quoter"])).run()
expected = {k: v for k, v in row.items() if k not in {"seed", "config"}}
if result.metrics != expected:
    differences = {k: [expected[k], v] for k, v in result.metrics.items() if v != expected[k]}
    raise SystemExit(f"Saved metrics differ: {differences}")
write_run(result, args.output)
print(f"Reproduced {args.study} / {args.role} / {args.seed}; metrics match exactly.")
