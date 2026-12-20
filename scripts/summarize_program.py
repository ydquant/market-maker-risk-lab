"""Turn an unchanged programme JSON into its reviewable research note."""

import argparse
from pathlib import Path
from statistics import mean

from mmrl.artifacts import read_json

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("--output", type=Path, required=True)
parser.add_argument("--figure", type=Path)
args = parser.parse_args()
report = read_json(args.input)
if args.output.exists() or (args.figure is not None and args.figure.exists()):
    raise SystemExit("Choose new summary and figure output paths.")
studies = report["studies"]
rows = []
for name in [
    "e01",
    "e02",
    "e03",
    "e04",
    "e05",
    "e06",
    "p01",
    "p02",
    "p04",
    "r01",
    "r03",
    "r04",
    "r05",
]:
    if "models" not in studies[name]:
        continue
    study = studies[name]
    baseline, candidate = study["rows"]["baseline"], study["rows"]["candidate"]
    lo, hi = study["paired_95_interval_cents"]
    rows.append(
        f"| {name.upper()} | {mean(r['net_pnl_cents'] for r in baseline):.2f} | "
        f"{mean(r['net_pnl_cents'] for r in candidate):.2f} | "
        f"{study['mean_difference_cents']:.2f} [{lo:.2f}, {hi:.2f}] | "
        f"{mean(r['filled_units'] for r in baseline):.1f} / "
        f"{mean(r['filled_units'] for r in candidate):.1f} | "
        f"{mean(r['quoted_notional_cent_seconds'] for r in baseline):.0f} / "
        f"{mean(r['quoted_notional_cent_seconds'] for r in candidate):.0f} |"
    )
steps = studies["e01"]["rows"]["baseline"][0]["config"]["steps"]
forecast = report["forecast_validation"]
source = report["provenance"]["package_source_sha256"]
text = (
    f"# Version {report['version']} synthetic research results\n\n"
    f"Run: {len(report['training_seeds'])} training episodes, selection seeds "
    f"{report['validation_seeds']}, "
    f"{len(report['test_seeds'])} test episodes per trading policy, {steps} one-millisecond "
    "world steps per episode plus delayed exits/reports. All evaluated test seeds are retained. "
    "All trading money below is in cents, not currency units.\n\n"
    f"The [machine-readable record]({args.input.name}) contains full per-seed metrics, "
    "configurations, fitted model coefficients, folds, development sweeps and provenance. "
    "These public seeds have now been inspected. Counterparties have finite budgets, "
    "but their behaviour is exogenous. This is synthetic evidence, not an untouched "
    "empirical holdout or proof of a trading edge.\n\n"
    "## Trading comparisons\n\n"
    "| Study | Baseline mean | Candidate mean | Paired difference [95% interval] | "
    "Filled units B / C | Quote notional-time B / C |\n"
    "|---|---:|---:|---:|---:|---:|\n"
    + "\n".join(rows)
    + "\n\nIntervals resample whole paired episodes; they are exploratory and not adjusted "
    "for multiple hypotheses. ES from one-second episodes is not a daily tail forecast. "
    "Unmatched participation is explicit; a lower loss with fewer quotes is not by itself "
    "an improved risk/service frontier. No negative result or seed was removed.\n\n"
)
hedge_study = studies["e05"]
if all(
    {k: v for k, v in a.items() if k != "config"} == {k: v for k, v in b.items() if k != "config"}
    for a, b in zip(hedge_study["rows"]["baseline"], hedge_study["rows"]["candidate"], strict=True)
):
    ratio = hedge_study["rows"]["candidate"][0]["config"]["hedge_ratio"]
    text += (
        f"E05 has identical paired metrics with fitted hedge ratio {ratio:.4f}. "
        "The cost-aware integer hedge is effectively inactive in this setting; this "
        "cohort provides no evidence about the value of active hedging. A separate "
        "execution test forces a carried exposure and checks actual B-book hedges "
        "and their costs. No parameters were retuned against this final cohort.\n\n"
    )
exit_result, recovery, capacity = (
    studies[k].get("reference", studies[k]) for k in ["r01", "r04", "r05"]
)
shared = studies["p03"]["results"]
text += (
    "## Controlled research models\n\n"
    f"P03 same final hedge: external units {shared['independent']['volume']} → "
    f"{shared['shared']['volume']}; fees {shared['independent']['fees_cents']} → "
    f"{shared['shared']['fees_cents']} cents. This is a shared-execution fixture, not a "
    "portfolio return estimate.\n\n"
    f"R01 matched admissions: {exit_result['matched_admissions']}; bounded synthetic exit-loss "
    f"ES {exit_result['baseline_exit_loss_es']:.3f} → "
    f"{exit_result['candidate_exit_loss_es']:.3f}. Its controlled loss units are not "
    "the exchange account's cents.\n\n"
    f"R04 Brier {recovery['baseline_brier']:.4f} → {recovery['candidate_brier']:.4f}; "
    f"matched false-recovery rate {recovery['baseline_false_recovery_rate']:.3f} → "
    f"{recovery['candidate_false_recovery_rate']:.3f}. Calibration/resumption scores "
    "are not trading P&L.\n\n"
    f"R05 dynamic minus static utility: {capacity['mean_utility_difference']:.3f}, "
    f"paired interval {capacity['paired_95_interval']}; {capacity['episodes']} new episodes. "
    "Utility subtracts running risk and terminal cost as well as hedge cost. "
    "It must not be presented as cash earned.\n\n"
    "R01/R04/R05 reference scores below are separate controlled checks; their trading rows "
    "use actual exchange P&L in the table. R02 preserves factor marginals under a circular "
    "depth shift; both coupling variants "
    "and their trading rows are in the JSON. R03 fits price, fill, latency and "
    "conditional hedge-cost heads. See the "
    "[experiment definitions](../docs/experiments.md).\n\n"
    "## Forecasts and reproduction\n\n"
    f"Calibration: {report['calibration']['orders']} matured probe orders, "
    f"{report['calibration']['fills']} conditional markout examples. Independent jump-family "
    f"forecast check: {forecast['orders']} orders; fill Brier {forecast['brier']:.4f}, "
    f"conditional markout MAE {forecast['markout_mae_ticks']} ticks. Reliability bins are "
    "saved in the JSON. The price target is 20 ms after the first eligible fill, referenced "
    "to the submission-time observed midpoint; fill eligibility is 20 ms from submission. "
    "A fitted model is not necessarily a good transferred model.\n\n"
    f"Package Python-source SHA-256: `{source}`. Version and Python/NumPy/SciPy versions "
    "are recorded alongside it. "
    f"Recorded Git source: `{report['provenance']['git_commit']}`; "
    f"dirty checkout: {report['provenance']['git_dirty']}. "
    "Use the recorded source and verify its fingerprint before reproduction.\n\n"
    "```bash\n"
    f"OPENBLAS_NUM_THREADS=1 uv run python scripts/run_full_program.py --steps {steps} "
    f"--train-episodes {len(report['training_seeds'])} "
    f"--test-episodes {len(report['test_seeds'])} "
    f"--workers {max(1, min(2, len(report['test_seeds']) // 2))} "
    f"--seed-start {report['test_seeds'][0]} --output artifacts/reproduced.json.gz\n"
    "uv run python scripts/summarize_program.py artifacts/reproduced.json.gz "
    "--output artifacts/reproduced.md\n```\n"
)
text += "## P&L sources and terminal risk\n\n"
text += (
    "| Study / role | Holding | Maker edge | Hedge edge | Exit edge | Fees | "
    "Mean residual | Hedge units |\n"
)
text += "|---|---:|---:|---:|---:|---:|---:|---:|\n"
for name, study in studies.items():
    if "rows" not in study:
        continue
    for role, values in study["rows"].items():
        metrics = [
            mean(row[key] for row in values)
            for key in [
                "holding_pnl_cents",
                "maker_edge_cents",
                "hedge_edge_cents",
                "exit_edge_cents",
                "fees_cents",
                "residual_inventory",
                "hedged_units",
            ]
        ]
        text += f"| {name.upper()} / {role} | "
        text += " | ".join(f"{v:.3f}" for v in metrics) + " |\n"
text += "\nAll monetary columns are cents; components reconcile exactly per episode.\n\n"
if "regime_matrix" in report:
    text += "## Complete regime matrix\n\n"
    text += (
        "| Regime | Competitive mean [95% interval] | Fitted mean | "
        "Paired improvement | Fitted residual |\n"
    )
    text += "|---|---:|---:|---:|---:|\n"
    from mmrl.evaluation import paired_interval

    for name, study in report["regime_matrix"].items():
        base = study["rows"]["baseline"]
        candidate = study["rows"]["candidate"]
        pnl = [row["net_pnl_cents"] for row in base]
        avg, low, high = paired_interval(pnl, [0] * len(pnl))
        text += (
            f"| {name} | {avg:.3f} [{low:.3f}, {high:.3f}] | "
            f"{mean(row['net_pnl_cents'] for row in candidate):.3f} | "
            f"{study['mean_difference_cents']:.3f} | "
            f"{mean(row['residual_inventory'] for row in candidate):.3f} |\n"
        )
    text += "\nThe final cohort is retained in every regime, including stress failures.\n\n"
if "interactions" in report:
    text += "## Selected 2×2 interactions\n\n"
    text += "| Controls | Interaction cents [paired 95% interval] |\n|---|---:|\n"
    for name, interaction in report["interactions"].items():
        low, high = interaction["paired_95_interval"]
        text += (
            f"| {name} | {interaction['mean_interaction_cents']:.3f} [{low:.3f}, {high:.3f}] |\n"
        )
    text += "\nEach value is Y11 − Y10 − Y01 + Y00 on paired seeds. All four cells are saved.\n\n"
aux = report["calibration"].get("auxiliary_counts")
if aux:
    text += f"Additional calibration counts/horizons: `{aux}`.\n\n"
    text += (
        f"Independent observed-latency MAE: {forecast.get('latency_mae_ms')} ms; "
        f"conditional hedge-cost MAE: {forecast.get('hedge_cost_mae_ticks')} ticks. "
        "These errors are measured on separate shifted-family probes, not refitted.\n"
    )
text += "\n## Risk alongside service\n\n"
text += (
    "| Study | Mean max drawdown B / C (cents) | Episode-loss ES B / C (cents) | "
    "Inventory-time B / C (unit-seconds) |\n|---|---:|---:|---:|\n"
)
for name, study in studies.items():
    if "rows" not in study:
        continue
    a, b = study["rows"]["baseline"], study["rows"]["candidate"]
    text += (
        f"| {name.upper()} | {mean(r['maximum_drawdown_cents'] for r in a):.3f} / "
        f"{mean(r['maximum_drawdown_cents'] for r in b):.3f} | "
        f"{study['baseline_es_975_cents']:.3f} / {study['candidate_es_975_cents']:.3f} | "
        f"{mean(r['inventory_unit_seconds'] for r in a):.3f} / "
        f"{mean(r['inventory_unit_seconds'] for r in b):.3f} |\n"
    )
text += (
    "\nCompare within each paired row: environments and initial inventories differ "
    "across experiments. Episode ES can be negative when the entire loss tail is "
    "profitable; it is not clipped to zero. Drawdown uses sampled world/final equity.\n"
)
if "interactions" in report:
    from mmrl.evaluation import paired_interval

    cells = report["interactions"]["inventory_queue"]["cells"]
    base, adaptive = [[row["net_pnl_cents"] for row in cells[i]["rows"]] for i in [0, 1]]
    avg, low, high = paired_interval(adaptive, base)
    text += (
        "\n## Controlled diagnostic contrasts\n\n"
        "E01's main comparison bundles a competitive heuristic with a fitted adaptive "
        "finite-action controller. It does not isolate a single mechanism. Holding "
        "forecasts and the finite-action architecture fixed, the adaptive inventory "
        f"switch from the 2×2 cells changes mean P&L by {avg:.3f} cents "
        f"[{low:.3f}, {high:.3f}]. A nonbinding soft limit can produce no effect.\n\n"
    )
    coupled, shifted = [studies["r02"][key] for key in ["coupled", "shifted_coupling"]]
    effects = []
    for i, seed in enumerate(report["test_seeds"]):
        parts = []
        for study in [coupled, shifted]:
            a, b = study["rows"]["candidate"][i], study["rows"]["baseline"][i]
            if a["seed"] != seed or b["seed"] != seed:
                raise ValueError("Dependence contrasts require the same paired cohort.")
            parts.append(a["net_pnl_cents"] - b["net_pnl_cents"])
        effects.append(parts[0] - parts[1])
    avg, low, high = paired_interval(effects, [0] * len(effects))
    text += (
        "R02's control-advantage contrast between coupled and shifted worlds "
        f"is {avg:.3f} cents [{low:.3f}, {high:.3f}]. This is a paired "
        "difference-in-differences diagnostic; matching marginals does not imply "
        "independence, and these intervals are not multiplicity adjusted.\n"
    )
if args.figure:
    import matplotlib.pyplot as plt

    names = [
        "e01",
        "e02",
        "e03",
        "e04",
        "e05",
        "e06",
        "p01",
        "p02",
        "p04",
        "r01",
        "r03",
        "r04",
        "r05",
    ]
    differences = [studies[n]["mean_difference_cents"] for n in names]
    intervals = [studies[n]["paired_95_interval_cents"] for n in names]
    errors = [
        [v - interval[0] for v, interval in zip(differences, intervals, strict=True)],
        [interval[1] - v for v, interval in zip(differences, intervals, strict=True)],
    ]
    fig, axis = plt.subplots(figsize=(10, 5), layout="constrained")
    axis.errorbar([n.upper() for n in names], differences, yerr=errors, fmt="o", color="#b85d2a")
    axis.axhline(0, color="#7b8791", linewidth=0.8)
    axis.set_ylabel("Candidate − baseline P&L (cents per synthetic episode)")
    axis.set_title("Synthetic model comparisons | paired whole-episode intervals")
    axis.set_xlabel("Unmatched activity; see the report for quote participation")
    args.figure.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.figure)
    plt.close(fig)
args.output.parent.mkdir(parents=True, exist_ok=True)
args.output.write_text(text)
print(args.output)
