"""Render all frozen fundamentals results, including unsuccessful comparisons."""

import argparse
from pathlib import Path
from statistics import mean

from mmrl.artifacts import read_json
from mmrl.evaluation import expected_shortfall

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("--output", type=Path, required=True)
parser.add_argument("--figure", type=Path)
args = parser.parse_args()
if args.output.exists() or (args.figure is not None and args.figure.exists()):
    raise SystemExit("Choose new summary and figure paths.")
report = read_json(args.input)
studies = report["studies"]
text = (
    f"# Fundamentals and frontier results — v{report['provenance']['version']}\n\n"
    f"{len(report['test_seeds'])} evaluation episodes per ordinary trading policy. "
    f"F08 uses {len(studies['f08']['test_seeds'])} separate options episodes. "
    "Training/selection folds, full rows and frozen model records remain in the "
    f"[compressed evidence]({args.input.name}). All money below is cents. "
    "Ordinary steps are milliseconds; each options world step is five minutes. "
    "These are different economic units and horizons, not comparable investment returns.\n\n"
    "## Trading comparisons\n\n"
    "| Study | Policy | Mean net | Difference [paired 95% interval] | "
    "Loss ES97.5 | Filled units | Residual | Two-sided service |\n"
    "|---|---|---:|---:|---:|---:|---:|---:|\n"
)
for key in ["f02", "f03", "f05", "f06", "f07", "n01"]:
    study = studies[key]
    for name, value in study["comparisons"].items():
        rows = study["rows"][name]
        lo, hi = value["paired_95_interval"]
        text += (
            f"| {key.upper()} | {name} | {value['mean_net_cents']:.3f} | "
            f"{value['mean_difference_cents']:.3f} [{lo:.3f}, {hi:.3f}] | "
            f"{value['loss_es_975_cents']:.3f} | {value['mean_filled_units']:.2f} | "
            f"{mean(r['metrics']['residual_inventory'] for r in rows):.3f} | "
            f"{mean(r['metrics']['two_sided_service_fraction'] for r in rows):.3f} |\n"
        )
match = studies["f03"]["exposure_match"]
text += (
    "\n| Exit model | Censored fraction | Completed episodes | "
    "Mean time to flat, completed only (ms) |\n"
    "|---|---:|---:|---:|\n"
)
for name, rows in studies["f02"]["rows"].items():
    completed = [
        r["metrics"]["time_to_flat_ms"] for r in rows if r["metrics"]["time_to_flat_ms"] >= 0
    ]
    duration = f"{mean(completed):.3f}" if completed else "n/a"
    censored = mean(r["metrics"]["exit_censored"] for r in rows)
    text += f"| {name} | {censored:.3f} | {len(completed)} | {duration} |\n"
text += (
    "\nIntervals resample whole paired episodes. They are exploratory, without multiplicity "
    "adjustment. Censored exits and negative outcomes stay in the data. A frozen terminal "
    "book can leave a profitable-looking marked position that cannot be exited at that mark.\n\n"
    "## Direction and disclosure\n\n"
    f"F03 selected directional target: {match['selected_target']}. Evaluation signed "
    f"inventory-time: maker {match['maker_signed_unit_seconds']:.4f}, aggressive reference "
    f"{match['reference_signed_unit_seconds']:.4f} unit-seconds. "
    f"Matched within the declared 10% tolerance: {match['matched_within_10pct']}. "
    "The aggressive reference is selected on training exposure, not evaluation P&L. "
    "An unmatched reference cannot establish a direction-neutral causal gain. Holding gains, "
    "execution edge, actual expenses and inventory-time are separately retained.\n\n"
    f"F06 signal/disclosure difference-in-differences: "
    f"{studies['f06']['disclosure_difference_in_differences']} cents. "
    "This is a particular noisy-signal/EWMA competitor model, not an equilibrium theorem.\n\n"
    "## Balance-sheet economics and service\n\n"
    "Cash P&L subtracts posted trading, impact and financing charges, with cash interest "
    "credited separately. Economic P&L additionally subtracts unposted net accrual and "
    "capital opportunity cost. Annual rates make little difference over a millisecond "
    "session; a separate one-year no-price-risk oracle exercises borrow and funding "
    "cash flows exactly. Capital opportunity cost is never deducted twice from ledger equity.\n\n"
    f"Descriptive nondominated operating points: "
    f"{studies['f05']['descriptive_frontier']['nondominated']}. "
    "The complete fixed spread/size grid is retained. It is not an evaluation-selected "
    "production policy. Quoting obligations are measured and breached rather than overriding "
    "hard risk limits. Declared announcement windows can be exempt.\n\n"
    "| Operating point | Mean cash P&L | Mean economic P&L | "
    "Capital cent-seconds | Service | Breach fraction |\n"
    "|---|---:|---:|---:|---:|---:|\n"
)
for name, rows in studies["f05"]["descriptive_frontier"]["evaluation"]["rows"].items():
    metrics = [r["metrics"] for r in rows]
    values = [
        mean(m[key] for m in metrics)
        for key in [
            "net_pnl_cents",
            "economic_pnl_cents",
            "capital_cent_seconds",
            "two_sided_service_fraction",
            "obligation_breached",
        ]
    ]
    text += f"| {name} | " + " | ".join(f"{v:.3f}" for v in values) + " |\n"
text += (
    "\n"
    "## Options and correlated exposures\n\n"
    f"Training-selected joint hedge aversion: {studies['f08']['selected_risk_aversion']}. "
    "Selection minimises training mean loss plus half ES90; it is not deep RL. "
    "European cash-settled options share the underlying, finite exchange and capital account. "
    "The CRR American valuation and explicit physical exercise/assignment functions have "
    "separate correctness tests; this cohort does not simulate an American exercise game.\n\n"
    "| Policy | Mean net cents | Loss ES97.5 | Mean fees | Hedge-tagged units | "
    "Max drawdown | Greek rejections |\n"
    "|---|---:|---:|---:|---:|---:|---:|\n"
)
for name, rows in studies["f08"]["rows"].items():
    metrics = [r["metrics"] for r in rows]
    text += (
        f"| {name} | {mean(m['net_pnl_cents'] for m in metrics):.3f} | "
        f"{expected_shortfall([-m['net_pnl_cents'] for m in metrics]):.3f} | "
        f"{mean(m['fees_cents'] for m in metrics):.3f} | "
        f"{mean(m['hedged_units'] for m in metrics):.3f} | "
        f"{mean(m['maximum_drawdown_cents'] for m in metrics):.3f} | "
        f"{mean(m['greek_rejections'] for m in metrics):.3f} |\n"
    )
text += (
    "\n| Policy | Mean residual shares | Mean residual option contracts | "
    "Exit censored fraction |\n"
    "|---|---:|---:|---:|\n"
)
for name, rows in studies["f08"]["rows"].items():
    values = [
        mean(r["metrics"][key] for r in rows)
        for key in ["residual_underlying_units", "residual_option_contracts", "exit_censored"]
    ]
    text += f"| {name} | " + " | ".join(f"{v:.3f}" for v in values) + " |\n"
text += (
    "\n| Policy | Mean sampled delta | RMS delta | Mean gamma | Mean vega |\n"
    "|---|---:|---:|---:|---:|\n"
)
for name, rows in studies["f08"]["rows"].items():
    metrics = [r["metrics"] for r in rows]
    text += (
        f"| {name} | {mean(m['mean_delta'] for m in metrics):.3f} | "
        f"{mean(m['rms_delta'] for m in metrics):.3f} | "
        f"{mean(m['mean_gamma'] for m in metrics):.3f} | "
        f"{mean(m['mean_vega'] for m in metrics):.3f} |\n"
    )
text += (
    "\n| Policy | Delta P&L | Gamma P&L | Vega P&L | Theta P&L | Cross terms | Residual |\n"
    "|---|---:|---:|---:|---:|---:|---:|\n"
)
for name, rows in studies["f08"]["rows"].items():
    metrics = [r["metrics"] for r in rows]
    values = [
        mean(m[key + "_pnl_cents"] for m in metrics) for key in ["delta", "gamma", "vega", "theta"]
    ]
    cross = mean(m["vanna_pnl_cents"] + m["charm_pnl_cents"] for m in metrics)
    residual = mean(m["greek_attribution_residual_cents"] for m in metrics)
    text += (
        f"| {name} | " + " | ".join(f"{value:.3f}" for value in [*values, cross, residual]) + " |\n"
    )
text += (
    "\nGreek P&L components plus residual reconcile to holding P&L, not net profit. "
    "Actual trading/financing/impact expenses remain separate. Exposure diagnostics use "
    "world-sampled actual positions/model states for every policy; they are not strategy inputs. "
    "A directional tilt is reported rather than silently credited as hedge quality.\n\n"
    "Greeks use delivered spot and a declared nominal volatility estimate for admission. News and "
    "volatility misspecification can change sensitivities after admission. Pretrade Greek "
    "boxes include pending buy/sell extremes; they are not a guarantee against jump losses. "
    "The full Greek history, fees, contracts, frozen selection and residuals are saved. "
    "Hedge-tagged units include the common paid inventory-challenge interventions, "
    "including in the no-active-hedge control.\n\n"
    "## Numerical sensitivity and independent market structures\n\n"
    "F04 compares repeated, scalar, reversed-batch and actual float32 model-head inference. "
    "Full quote paths, fill/order hashes, complete metrics and near-tie margins are saved. "
    "A constructed threshold flips under float32 rounding even when ordinary episodes do not. "
    "A separate fresh-process one/two-thread report covers CPU layout sensitivity.\n\n"
    "| Layout | Quote decisions | Changed quotes | Unequal fill paths |\n"
    "|---|---:|---:|---:|\n"
)
for mode in ["batch_repeat", "scalar", "reversed", "float32"]:
    rows = [r for r in studies["f04"]["rows"] if r["mode"] == mode]
    text += (
        f"| {mode} | {sum(r['decisions'] for r in rows)} | "
        f"{sum(r['changed'] for r in rows)} | "
        f"{sum(not r['fill_path_equal'] for r in rows)} |\n"
    )
learning = studies["f09"]["controlled_q_learning"]
text += (
    "\n## Distribution and intervention diagnostics\n\n"
    "F01 retains spread/depth/imbalance, order-message intervals, return tails, volatility "
    "clustering and trade-sign statistics. Visible/blind intervention paths retain both signs. "
    "A specified linear impact kernel is a declared mechanism, not emergent empirical realism. "
    "No LOB-Bench score or agreement with real ES/NQ events is asserted. The following "
    "means weight each retained observation equally, rather than weighting episode means equally. "
    "Markouts are per unit, per fill record; unavailable end horizons remain censored.\n\n"
    "| Generator | Spread ticks | Visible depth units | Message gap ns | "
    "20 ms markout cents | Markout records |\n"
    "|---|---:|---:|---:|---:|---:|\n"
)
for name, generator in studies["f01"]["generators"].items():
    diagnostics = generator["diagnostics"]
    groups = [[d[key] for d in diagnostics] for key in ["spread", "depth", "message_gap_ns"]]
    groups.append([d["fill_markouts"]["20"]["per_unit_cents"] for d in diagnostics])
    counts = [sum(s["count"] for s in group) for group in groups]
    means = [
        sum(s["count"] * s["mean"] for s in group) / max(n, 1)
        for group, n in zip(groups, counts, strict=True)
    ]
    text += f"| {name} | " + " | ".join(f"{v:.3f}" for v in means) + f" | {counts[-1]} |\n"
text += (
    "\n## Structural transfer and controlled learning\n\n"
    "F09 trains spread selection separately under diffusion, queue-conditioned Poisson "
    "price events and self-exciting signed events, then evaluates every source/target pair. "
    "Training scores and all transfer rows are saved, including ranking failures. "
    "Each cell below is mean net account cents on the target generator; it is not "
    "a return normalised for exposure or service.\n\n"
    "| Training generator | Target generator | Selected half-spread ticks | Mean net cents |\n"
    "|---|---|---:|---:|\n"
)
for source, targets in studies["f09"]["transfer"].items():
    for target, rows in targets.items():
        distance = rows[0]["config"]["quote_distance"]
        value = mean(r["metrics"]["net_pnl_cents"] for r in rows)
        text += f"| {source} | {target} | {distance:.1f} | {value:.3f} |\n"
text += (
    "\n"
    f"Controlled finite-MDP Q learning: optimal utility {learning['optimal_value']:.6f}; "
    f"learned utility {learning['learned_value']:.6f}; exact regret "
    f"{learning['exact_regret']:.6f}, after {learning['updates']} generative training queries. "
    "Utility is in sandbox quote-tick units, not account cents. Later continuation "
    "layers train before earlier stages. The exchange is not this MDP.\n\n"
    f"Package source SHA-256: {report['provenance']['package_source_sha256']}.\n"
)
args.output.parent.mkdir(parents=True, exist_ok=True)
args.output.write_text(text)
if args.figure:
    import matplotlib.pyplot as plt
    import numpy as np

    plt.rcParams.update({"svg.hashsalt": "mmrl-v04-frontier"})
    fig, axes = plt.subplots(2, 2, figsize=(12, 8), layout="constrained")
    for axis, key in zip(axes.flat, ["f02", "f03", "f07", "n01"], strict=True):
        names = list(studies[key]["comparisons"])
        values = [studies[key]["comparisons"][n]["mean_difference_cents"] for n in names]
        bounds = [studies[key]["comparisons"][n]["paired_95_interval"] for n in names]
        error = [
            [v - b[0] for v, b in zip(values, bounds, strict=True)],
            [b[1] - v for v, b in zip(values, bounds, strict=True)],
        ]
        axis.errorbar(np.arange(len(names)), values, yerr=error, fmt="o", color="#b85d2a")
        axis.set_xticks(np.arange(len(names)), [n.replace("_", "\n") for n in names], fontsize=8)
        axis.axhline(0, color="grey", linewidth=0.7)
        axis.set_title(key.upper())
        axis.set_ylabel("Paired net difference (cents)")
    fig.suptitle("Synthetic fundamentals controls | every declared policy retained")
    args.figure.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.figure, metadata={"Date": None})
    plt.close(fig)
print(args.output)
