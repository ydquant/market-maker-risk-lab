"""Draw the complete structural audit and paired friction contributions."""

import argparse
from pathlib import Path

import matplotlib.pyplot as plt

from mmrl.artifacts import read_json
from mmrl.evaluation import paired_interval

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("--output", type=Path, required=True)
parser.add_argument("--preview", type=Path)
args = parser.parse_args()
if args.output.exists() or (args.preview is not None and args.preview.exists()):
    parser.error("Choose new figure output paths.")
report = read_json(args.input)
labels = {
    "competitive_quote": "Competitive",
    "behind_competitors": "Behind liquidity",
    "fragmented_feed": "Fragmented feed",
    "own_book_features": "Own-book features",
    "old_volatility": "Higher volatility",
    "own_valuation": "Own-book marks",
    "legacy_combination": "Legacy combination",
}
plt.rcParams.update({"svg.hashsalt": "mmrl-v03-audit", "font.size": 10})
fig, axes = plt.subplots(1, 2, figsize=(12, 4.7), layout="constrained")
for i, case in enumerate(report["structural"].values()):
    values = [row["net_pnl_cents"] for row in case["rows"]]
    mean, low, high = paired_interval(values, [0] * len(values))
    axes[0].barh(i, mean, color="#5686a3" if mean >= 0 else "#b85d2a")
    axes[0].errorbar(mean, i, xerr=[[mean - low], [high - mean]], fmt="none", color="#26323c")
axes[0].set_yticks(range(len(labels)), [labels[name] for name in report["structural"]])
axes[0].invert_yaxis()
axes[0].set_title("Structural cases | mean net P&L")
axes[0].set_xlabel("Cents per synthetic episode; 95% intervals")
effects = report["shapley_effects"]
for i, effect in enumerate(effects):
    value = effect["pnl_effect_cents"]
    low, high = effect["paired_95_interval"]
    axes[1].barh(i, value, color="#b85d2a")
    axes[1].errorbar(value, i, xerr=[[value - low], [high - value]], fmt="none", color="#26323c")
axes[1].set_yticks(range(len(effects)), [r["factor"].replace("_", " ") for r in effects])
axes[1].invert_yaxis()
axes[1].set_title("Exact Shapley friction attribution")
axes[1].set_xlabel("Paired P&L effect (cents); 95% intervals")
for axis in axes:
    axis.axvline(0, color="#7b8791", linewidth=0.8)
    axis.grid(axis="x", alpha=0.15)
fig.suptitle(f"Simulator economics | {len(report['seeds'])} complete paired seeds")
fig.supxlabel(
    "One-cent tick value; 1000 ms + terminal-book exits. Assumed synthetic worlds.\n"
    "All cases retained; effects are conditional on this audit design.",
    fontsize=9,
)
args.output.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(args.output, metadata={"Date": None})
if args.preview is not None:
    args.preview.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.preview, metadata={"Date": None})
plt.close(fig)
print(args.output)
