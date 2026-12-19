"""Make a small report from the complete paired pilot outputs."""

import argparse
import json
from pathlib import Path
from statistics import mean

from mmrl.experiments import STUDIES

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--input", type=Path, required=True)
parser.add_argument("--output", type=Path, required=True)
args = parser.parse_args()
rows = []
bundle = {}
for name in STUDIES:
    result = json.loads((args.input / f"{name}.json").read_text())
    a, b = result["results"]["candidate"], result["results"]["baseline"]
    expected_seeds = list(range(result["sessions_per_policy"]))
    if [r["seed"] for r in a] != expected_seeds or [r["seed"] for r in b] != expected_seeds:
        raise SystemExit(f"Incomplete paired seeds in {name}")
    bundle[name] = result
    rows.append(
        f"| {name} | {mean(r['net_pnl_cents'] for r in b):.2f} | "
        f"{mean(r['net_pnl_cents'] for r in a):.2f} | "
        f"{result['mean_pnl_difference_cents']:.2f} | "
        f"{mean(r['filled_units'] for r in b):.1f} / "
        f"{mean(r['filled_units'] for r in a):.1f} |"
    )
counts = {result["sessions_per_policy"] for result in bundle.values()}
lengths = {result["steps_per_session"] for result in bundle.values()}
if len(counts) != 1 or len(lengths) != 1:
    raise SystemExit("The summary requires matched session counts and lengths across studies.")
sessions, steps = counts.pop(), lengths.pop()
text = (
    "# Initial synthetic pilots\n\n"
    "These are short execution demonstrations, not empirical strategy validation. "
    f"Each row uses {sessions} paired seed sessions (0-{sessions - 1}), with {steps:,} "
    "one-millisecond world steps per session. Starting capital is 1,000,000 cents, "
    "maker fees are zero, "
    "and taker fees are one cent per unit. All seven comparisons retain every session.\n\n"
    "| Study | Baseline mean P&L (cents) | Candidate mean P&L (cents) | "
    "Difference (cents) | Baseline / candidate filled units |\n"
    "|---|---:|---:|---:|---:|\n" + "\n".join(rows) + "\n\n"
    "A wider spread can appear safer because it receives few or no fills. "
    "Hedging can lose money after costs, and coordinated quoting can perform worse. "
    "The next research comparisons need matched participation/risk frontiers, "
    "stronger models and independent validation.\n\n"
    "The machine-readable companion retains all per-seed metrics and exploratory "
    "paired intervals. ES estimates from ten one-second episodes are not reliable "
    "estimates of live tail risk. The reference seed-42 chart uses a separate seed.\n\n"
    "Reproduce with `python scripts/run_pilots.py --seeds 10 --steps 1000 "
    "--output artifacts/pilots`, then run this summary script on that directory.\n"
)
args.output.parent.mkdir(parents=True, exist_ok=True)
args.output.write_text(text)
args.output.with_suffix(".json").write_text(json.dumps(bundle, indent=2) + "\n")
