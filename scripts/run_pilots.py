"""Run the seven pilot comparisons and retain every session, including losses."""

import argparse
from pathlib import Path

from mmrl.artifacts import write_json
from mmrl.experiments import STUDIES, run_study

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--seeds", type=int, default=10)
parser.add_argument("--steps", type=int, default=1000)
parser.add_argument("--output", type=Path, default=Path("artifacts/pilots"))
args = parser.parse_args()
if args.output.exists() and any(args.output.iterdir()):
    raise SystemExit("Choose a new or empty output directory.")
args.output.mkdir(parents=True, exist_ok=True)
for name in STUDIES:
    result = run_study(name, seeds=args.seeds, steps=args.steps)
    write_json(args.output / f"{name}.json", result)
    print(f"{name}: {result['mean_pnl_difference_cents']:.3f} cents mean difference", flush=True)
