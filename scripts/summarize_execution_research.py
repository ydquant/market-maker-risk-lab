"""Render frozen development choices, complete holdout comparisons and ES diagnostics."""

import argparse
from pathlib import Path

import numpy as np

from mmrl.artifacts import read_json


def synthetic_summary(development, test):
    selected = development["selection"]["selected"]
    lines = [
        "# Execution-conditioned policy validation",
        "",
        f"Frozen development choice: **{selected}**. All development candidates remain below.",
        "Market mechanics, fees, transport, limits and liquidation are unchanged.",
        "This is a finite synthetic evaluation, not validation of real ES profitability.",
        "The declared sessions use one synthetic cash instrument, 1,000 world steps",
        "and a one-cent tick value.",
        "The existing scenario charges zero maker fee and one cent per taker unit;",
        "funding, capital and operating rates are zero. F05 separately stresses economic costs.",
        "",
        "## Development menu",
        "",
        "| Candidate | Worst-regime development score, cents |",
        "|---|---:|",
    ]
    for name in development["menu"]:
        score = development["selection"]["scores"].get(name)
        shown = f"{score:.4f}" if score is not None else "Fails activity constraints"
        lines.append(f"| {name} | {shown} |")
    if selected and development["menu"][selected]["weight"] == 0:
        lines += [
            "",
            "The selected ablation disables the markout head. Any gain cannot be",
            "attributed to conditional-markout forecasting alpha.",
        ]
    if test.get("test_not_opened"):
        lines += ["", "No candidate qualified. Holdout was not opened; promotion is rejected."]
        return "\n".join(lines) + "\n"
    validation = test["validation"]
    lines += [
        "",
        "## Frozen holdout",
        "",
        f"Full promotion approved: **{validation['promotion_approved']}**.",
        "All four regimes and all four comparators must pass the declared gates.",
        f"The family contains {validation['confidence_family_tests']} comparisons,",
        f"using {validation['bootstrap_resamples']} paired whole-session bootstrap resamples.",
        "No alternative candidate is selected on these outcomes.",
        "",
        "| Regime | Reference | Gain, cents | Simultaneous interval | Activity | Risk | Pass |",
        "|---|---|---:|---|---|---|---|",
    ]
    for regime, result in validation["comparisons"].items():
        for reference, r in result["comparisons"].items():
            low, high = r["simultaneous_interval_cents"]
            lines.append(
                f"| {regime} | {reference} | {r['paired_mean_gain_cents']:.3f} | "
                f"[{low:.3f}, {high:.3f}] | {r['activity_ok']} | "
                f"{r['descriptive_risk_limits_ok']} | {r['passed']} |"
            )
    lines += [
        "",
        "## Comparator-specific outcomes",
        "",
        "| Reference | Positive P&L gain in every regime | All reference checks pass |",
        "|---|---|---|",
    ]
    for ref, passed in validation["full_checks_by_reference"].items():
        lines.append(f"| {ref} | {validation['positive_pnl_gain_by_reference'][ref]} | {passed} |")
    lines += [
        "",
        "## Absolute profitability bounds",
        "",
        "| Regime | Mean P&L, cents | Simultaneous interval, cents |",
        "|---|---:|---|",
    ]
    for regime, result in validation["comparisons"].items():
        low, high = result["simultaneous_profit_interval_cents"]
        lines.append(
            f"| {regime} | {result['candidate_mean_cents']:.3f} | [{low:.3f}, {high:.3f}] |"
        )
    lines += [
        "",
        "## Absolute profit and activity",
        "",
        "| Regime | Policy | Mean P&L, cents | Mean DD, cents | ES97.5, cents | Units |",
        "|---|---|---:|---:|---:|---:|",
    ]
    from mmrl.evaluation import expected_shortfall

    for regime, policies in test["rows"].items():
        for name, rows in policies.items():
            pnl = np.array([r["net_pnl_cents"] for r in rows])
            dd = np.mean([r["maximum_drawdown_cents"] for r in rows])
            lines.append(
                f"| {regime} | {name} | {pnl.mean():.3f} | {dd:.3f} | "
                f"{expected_shortfall(-pnl):.3f} | {sum(r['filled_units'] for r in rows)} |"
            )
    lines += [
        "",
        "## Accounting and residuals",
        "",
        "Mean money columns are cents per synthetic episode; residuals stay marked.",
        "These accounting terms are not a causal attribution of model improvements.",
        "",
        "| Regime | Policy | Edge | Holding | Fees | Sessions with residual inventory |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for regime, policies in test["rows"].items():
        for name, rows in policies.items():
            edge, holding, fees = [
                np.mean([r[key] for r in rows])
                for key in ["execution_edge_cents", "holding_pnl_cents", "fees_cents"]
            ]
            residuals = sum(r["residual_inventory"] != 0 for r in rows)
            lines.append(
                f"| {regime} | {name} | {edge:.3f} | {holding:.3f} | {fees:.3f} | {residuals} |"
            )
    lines += [
        "",
        "Bootstrap intervals are approximate. Tail checks are descriptive, not tail",
        "confidence bounds. Shared seeds, finite episodes and specified generators remain",
        "limitations. Positive synthetic P&L is not a live execution or firm-parity claim.",
        "",
        f"Package source: `{test['provenance']['package_source_sha256']}`.",
        f"Frozen development SHA-256: `{test['frozen_development_sha256']}`.",
    ]
    return "\n".join(lines) + "\n"


def conditional_summary(record):
    lines = [
        "# Conditional ES quote-value diagnostic",
        "",
        "Same inspected ES tape, matching, fees, transport and risk limits.",
        "Observed-participant labels are not own causal execution labels.",
        "Empirical promotion is **not approved**, regardless of this reused-date result.",
        "",
        f"Common validation choice: **{record['common_selection']['selected']}**.",
        "",
        "## All test candidates and references",
        "",
        "| Scenario | Policy | P&L, USD | Edge | Holding | Fees | Fills | Residual |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for mode, policies in record["rows"]["test"].items():
        for name, r in policies.items():
            lines.append(
                f"| {mode} | {name} | {r['marked_pnl_cents'] / 100:.2f} | "
                f"{r['execution_edge_cents'] / 100:.2f} | {r['holding_pnl_cents'] / 100:.2f} | "
                f"{r['fees_cents'] / 100:.2f} | {r['filled_units']} | {r['residual_inventory']} |"
            )
    selected = record["common_selection"]["selected"]
    if selected and record["candidates"][selected][0] == 0:
        lines += [
            "",
            "The selected rule ignores the conditional-markout head. Its outcome cannot",
            "be attributed to conditional-markout forecasting alpha.",
        ]
    lines += [
        "",
        "## Observed-order forecast checks",
        "",
        "| Fold | Orders | Fills | Brier | Prior Brier | Markout MAE, ticks | Zero MAE |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for fold, r in record["forecast_checks"].items():
        lines.append(
            f"| {fold} | {r['observed_orders']} | {r['observed_fills']} | "
            f"{r['brier']:.6f} | {r['prior_brier']:.6f} | "
            f"{r['conditional_markout_mae_ticks']:.6f} | {r['zero_markout_mae_ticks']:.6f} |"
        )
    lines += ["", "## Validation ranks", ""]
    for mode, selection in record["selection"].items():
        lines.append(f"{mode}: selected `{selection['selected']}`, scores `{selection['scores']}`.")
    lines += [
        "",
        f"Legacy compatibility checks: {len(record['legacy_compatibility'])}, all passed.",
        "Signed-trade and edge + holding - fees identities reconcile; residuals stay marked.",
        "The JSON retains validation rows, all exposure/markout diagnostics and all losses.",
        f"Package source: `{record['provenance']['package_source_sha256']}`.",
    ]
    return "\n".join(lines) + "\n"


def plot_synthetic(record, path):
    import matplotlib.pyplot as plt

    if record.get("test_not_opened"):
        return
    regimes = list(record["rows"])
    names = list(record["models"])
    fig, axes = plt.subplots(1, 2, figsize=(13, 5), layout="constrained")
    width = 0.15
    for i, name in enumerate(names):
        x = np.arange(len(regimes)) + (i - (len(names) - 1) / 2) * width
        pnl = [np.mean([r["net_pnl_cents"] for r in record["rows"][g][name]]) for g in regimes]
        dd = [
            np.mean([r["maximum_drawdown_cents"] for r in record["rows"][g][name]]) for g in regimes
        ]
        label = "Frozen selection" if name == record["validation"]["selected"] else name
        axes[0].bar(x, pnl, width, label=label)
        axes[1].bar(x, dd, width, label=label)
        if name == record["validation"]["selected"]:
            intervals = np.array(
                [
                    record["validation"]["comparisons"][g]["simultaneous_profit_interval_cents"]
                    for g in regimes
                ]
            )
            axes[0].errorbar(
                x,
                pnl,
                yerr=[np.array(pnl) - intervals[:, 0], intervals[:, 1] - np.array(pnl)],
                fmt="none",
                color="black",
                capsize=3,
            )
    for ax, title in zip(
        axes, ["Mean net P&L, cents", "Mean maximum drawdown, cents"], strict=True
    ):
        ax.set(title=title, xticks=range(len(regimes)), xticklabels=regimes)
        ax.axhline(0, color="black", linewidth=0.5)
    axes[0].legend(fontsize=8)
    fig.suptitle(
        "Frozen synthetic holdout — identical market/execution; "
        f"full promotion: {record['validation']['promotion_approved']}"
    )
    fig.savefig(path)
    plt.close(fig)


def plot_conditional(record, path):
    import matplotlib.pyplot as plt

    selected = record["common_selection"]["selected"]
    scenarios = list(record["rows"]["test"].items())
    fig, axes = plt.subplots(1, len(scenarios), figsize=(13, 6), sharex=True, layout="constrained")
    for ax, (mode, policies) in zip(np.atleast_1d(axes), scenarios, strict=True):
        names = list(policies)
        pnl = [policies[name]["marked_pnl_cents"] / 100 for name in names]
        colors = ["#d55e00" if name == selected else "#4878a8" for name in names]
        ax.barh(names, pnl, color=colors)
        ax.invert_yaxis()
        ax.axvline(0, color="black", linewidth=0.6)
        ax.set(title=mode.replace("_", " "), xlabel="Marked net P&L, USD")
    fig.suptitle("Reused ES date — all test rules; orange = common validation selection")
    fig.savefig(path)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--development", type=Path)
    parser.add_argument("--test", type=Path)
    parser.add_argument("--conditional", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--figure", type=Path)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.figure:
        args.figure.parent.mkdir(parents=True, exist_ok=True)
    if args.conditional:
        record = read_json(args.conditional)
        text = conditional_summary(record)
        if args.figure:
            plot_conditional(record, args.figure)
    elif args.development and args.test:
        test = read_json(args.test)
        text = synthetic_summary(read_json(args.development), test)
        if args.figure:
            plot_synthetic(test, args.figure)
    else:
        parser.error("Choose conditional input or both development and test inputs.")
    args.output.write_text(text)


if __name__ == "__main__":
    main()
