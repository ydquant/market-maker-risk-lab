"""Summarise unchanged economic audit output, with units and counterfactual limits."""

import argparse
from pathlib import Path
from statistics import mean

from mmrl.artifacts import read_json
from mmrl.evaluation import paired_interval

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("--output", type=Path, required=True)
args = parser.parse_args()
if args.output.exists():
    parser.error("Choose a new report output.")
r = read_json(args.input)
text = (
    f"# Simulator economics audit — v{r['provenance']['version']}\n\n"
    f"Full paired audit: {len(r['seeds'])} seeds, {r['steps']} one-millisecond world steps "
    "per episode plus delayed exits/reports. Money is in cents, one cent per tick/unit. "
    f"[All rows, configurations and provenance]({args.input.name}).\n\n"
    "## Independent tractable market\n\n"
    "The oracle quotes at ±2 ticks for 100 independent customer opportunities, arrival "
    "probability 0.5, terminal crossing at two ticks plus one-cent fee. Informed moves "
    "are three ticks; high-fee maker cost is two cents. Each case retains 1000 seeds.\n\n"
    "| World | Exact expectation | Simulated mean [95% interval] | Error / standard error |\n"
    "|---|---:|---:|---:|\n"
)
for name, case in r["oracles"].items():
    low, high = case["mean_95_interval"]
    text += (
        f"| {name} | {case['expected_pnl_cents']:.3f} | "
        f"{case['mean_pnl_cents']:.3f} [{low:.3f}, {high:.3f}] | "
        f"{case['error_standard_errors']:.3f} |\n"
    )
text += (
    "\nThis validates spread capture, adverse selection and fee losses in a known model. "
    "It is independent of the richer simulator's profitability.\n\n"
    "## Structural checks in the event simulator\n\n"
    "Competitive means unit quotes with one-tick half-spread around the delayed "
    "external midpoint minus 0.15 ticks per inventory unit, "
    "post-only background, 0.15 volatility and 30% informed mixture. Each changed "
    "case retains the same seed cohort.\n\n"
    "| Case | Mean net P&L [95% interval] | Maker edge | Holding P&L | Exit edge | Fees | "
    "Filled units | Mean residual |\n|---|---:|---:|---:|---:|---:|---:|---:|\n"
)
for name, case in r["structural"].items():
    rows = case["rows"]
    pnl = [row["net_pnl_cents"] for row in rows]
    average, low, high = paired_interval(pnl, [0] * len(pnl))
    columns = [
        mean(row[key] for row in rows)
        for key in [
            "maker_edge_cents",
            "holding_pnl_cents",
            "exit_edge_cents",
            "fees_cents",
            "filled_units",
            "residual_inventory",
        ]
    ]
    text += f"| {name} | {average:.3f} [{low:.3f}, {high:.3f}] | "
    text += " | ".join(f"{value:.3f}" for value in columns) + " |\n"
text += (
    "\nMaker edge + holding P&L + hedge/exit edge − fees reconciles to net P&L per seed. "
    "The legacy combination restores old economic assumptions on the current random-stream "
    "and accounting engine; it is not an exact historical replay. Isolated changes can "
    "help or hurt because of interactions, queue rank and participation.\n\n"
    "## Complete friction attribution\n\n"
    "Every combination of five switches is evaluated. Exact Shapley values average over "
    "every ordering and sum per seed to all-on minus all-off P&L. Negative values reduce "
    "profit in this declared comparison.\n\n"
    "| Switch | P&L contribution [paired 95% interval] |\n|---|---:|\n"
)
for effect in r["shapley_effects"]:
    low, high = effect["paired_95_interval"]
    text += f"| {effect['factor']} | {effect['pnl_effect_cents']:.3f} [{low:.3f}, {high:.3f}] |\n"
off, on = [
    mean(row["net_pnl_cents"] for row in case["rows"])
    for case in [r["factorial"][0], r["factorial"][-1]]
]
text += (
    f"\nAll off: {off:.3f}; all on: {on:.3f}; total difference: {on - off:.3f} cents. "
    "All-off holds residual inventory at the last external mark. Exit-on pays executable "
    "unwind costs; this difference is not a free guaranteed way to avoid losses. "
    "Intervals are exploratory whole-episode resampling and not multiplicity adjusted.\n\n"
    "## What was repaired\n\n"
    "- Competitive baseline quotes replace an automatically disadvantaged reference.\n"
    "- External marks exclude our quotes; coherent snapshots prevent transient-book artefacts.\n"
    "- Customer opportunities consume a policy-independent random stream.\n"
    "- Counterparties have finite budgets and inventory reservations; matching conserves wealth.\n"
    "- Risk horizons are distinct; covariance avoids one-millisecond attenuation.\n"
    "- Entry edge and forecast targets share the same observed midpoint reference.\n"
    "- Queue volume decays with time and keep/replace uses both inventory-risk moments.\n"
    "- Exit, recovery and capacity models act on real orders with pending-liability accounting.\n\n"
    "The corrected forecast target is future mark minus the frozen observed midpoint. "
    "Adding it to observed entry edge gives future mark minus execution price exactly; "
    "the intervening move is neither omitted nor credited twice. Actual ledger P&L remains "
    "holding gains plus execution edge minus fees.\n\n"
    "Synthetic reference profit checks mechanics under declared assumptions. "
    "Stress losses, forecast errors, activity matching and empirical calibration "
    "remain research questions. No negative seed was removed.\n\n"
    f"Package source SHA-256: `{r['provenance']['package_source_sha256']}`.\n\n"
    "Reproduce with `uv run mmrl audit --steps 1000 --seeds 32 "
    "--output artifacts/audit.json.gz`, then run this script on that file.\n"
)
args.output.parent.mkdir(parents=True, exist_ok=True)
args.output.write_text(text)
print(args.output)
