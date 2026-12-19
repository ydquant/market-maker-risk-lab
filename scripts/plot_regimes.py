"""Plot every episode in the frozen regime matrix, without clipping losses."""

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from mmrl.artifacts import read_json

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("--output", type=Path, required=True)
args = parser.parse_args()
if args.output.exists():
    parser.error("Choose a new figure output.")
report = read_json(args.input)
plt.rcParams.update({"svg.hashsalt": "mmrl-v03-regimes", "font.size": 10})
fig, axes = plt.subplots(2, 2, figsize=(11, 7), layout="constrained")
for axis, (name, study) in zip(axes.flat, report["regime_matrix"].items(), strict=True):
    values = [
        [r["net_pnl_cents"] for r in study["rows"][role]] for role in ["baseline", "candidate"]
    ]
    axis.boxplot(values, showfliers=False)
    axis.set_xticks([1, 2], ["Competitive", "Fitted"])
    for i, (rows, colour) in enumerate(zip(values, ["#5686a3", "#b85d2a"], strict=True)):
        jitter = np.random.default_rng(42).uniform(-0.15, 0.15, len(rows))
        axis.scatter(i + 1 + jitter, rows, s=12, alpha=0.45, color=colour)
        axis.scatter(i + 1, np.mean(rows), marker="D", s=45, color=colour, edgecolor="black")
    axis.axhline(0, color="#7b8791", linewidth=0.8)
    axis.set_title(name.capitalize())
    axis.set_ylabel("Net P&L (cents per episode)")
    axis.grid(axis="y", alpha=0.15)
fig.suptitle(f"Declared synthetic regimes | {len(report['test_seeds'])} evaluation episodes each")
fig.supxlabel(
    "Every point retained; diamonds = means. 1000 ms + delayed exits. "
    "Maker fee 0, taker fee 1 cent; marked residuals remain in results.",
    fontsize=9,
)
args.output.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(args.output, metadata={"Date": None})
plt.close(fig)
print(args.output)
