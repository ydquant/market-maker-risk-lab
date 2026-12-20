"""Summarize aggregate empirical evidence without publishing market-data rows."""

import argparse
from pathlib import Path

from mmrl.artifacts import read_json


def summarize(report):
    audit = report["audit"]["counts"]
    reference = report["book_reference"]
    fill = report["observational_fills"]
    returns = report["unconditional_returns"]
    markouts = report["conditional_markouts"]
    lines = [
        "# Empirical feed assessment",
        "",
        report["conclusion"],
        "",
        f"Evidence: **{report['specification']['evidence_kind']}**, "
        f"{report['specification']['symbol']}.",
        f"Source fingerprint: `{report['provenance']['package_source_sha256']}`.",
        "",
        f"Reconstructed {audit['records']:,} records into {audit['complete_events']:,} complete "
        f"events.",
        f"Matured observed-order landmarks: {audit['matured_probes']:,}; right-censored: "
        f"{audit.get('censored_probes', 0):,}.",
        "",
    ]
    if reference:
        counts = reference["counts"]
        lines += [
            f"Provider BBO comparison: **{counts.get('compared', 0):,} matched, "
            f"{counts.get('mismatched', 0):,} mismatched**;",
            f"{counts.get('unmatched_reconstruction', 0):,} unmatched reconstructed records, "
            f"{counts.get('unmatched_reference', 0):,} unmatched reference rows.",
            "This verifies matched visible direct-book prices and quantities. It does not "
            "verify implied books, every depth level, or hypothetical own fills.",
            "",
        ]
    lines += [
        "## Held-out predictions",
        "",
        "| Target | Test score | Simple reference | Test observations |",
        "|---|---:|---:|---:|",
        f"| Observed-order execution Brier | {fill['test']['brier']:.6g} | "
        f"{fill['test']['constant_prior_brier']:.6g} | {fill['test']['count']:,} |",
        f"| Unconditional return MAE, ticks | {returns['test']['mae_ticks']:.6g} | "
        f"{returns['test']['zero_forecast_mae_ticks']:.6g} | {returns['test']['count']:,} |",
        f"| Conditional markout MAE, ticks | {markouts['mae_ticks']:.6g} | "
        f"{markouts['constant_mean_mae_ticks']:.6g} | {markouts['test_count']:,} |",
        "",
        "Lower is better. Execution and markout labels describe other observed participants "
        "after their Add event, including their later cancellation/repricing decisions. They do "
        "not measure our own fills.",
        "",
        "## Generated-market fidelity",
        "",
        "| Diagnostic | Mean generated/test Wasserstein distance | Validation/test distance |",
        "|---|---:|---:|",
    ]
    generated = report["fidelity"]["generated_vs_heldout"]
    drift = report["fidelity"]["validation_vs_test"]
    for key in ["spread", "depth", "imbalance", "returns", "absolute_returns"]:
        values = [
            r["metrics"][key]["distance"]["wasserstein"] for r in generated if key in r["metrics"]
        ]
        if values and key in drift:
            lines.append(
                f"| {key} | {sum(values) / len(values):.6g} | "
                f"{drift[key]['distance']['wasserstein']:.6g} |"
            )
    lines += [
        "",
        "Distances have each diagnostic's units; they cannot be added or interpreted as a "
        "realism percentage. Generation uses training data only. Clock samples and first "
        "held-out slices are matched in length; a few short paths cannot establish tail or "
        "impact fidelity.",
        "",
        "## Historical no-impact scenarios",
        "",
        "| Policy | Test marked P&L, cents | Filled units | Fees, cents | Residual units | "
        "Drawdown, cents |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, row in report["replay"]["rows"]["test"].items():
        lines.append(
            f"| {name} | {row['marked_pnl_cents']:.3f} | {row['filled_units']} | "
            f"{row['fees_cents']} | {row['residual_inventory']} | "
            f"{row['maximum_drawdown_cents']:.3f} |"
        )
    lines += [
        "",
        "Selection used validation marked P&L within each declared fill scenario; every test "
        "candidate is retained.",
        "",
    ]
    for mode, value in report["replay"]["validation_selection"].items():
        lines.append(f"- {mode}: validation selected `{value['selected']}`.")
    lines += [
        "",
        "Trade-through and visible-queue assumptions are alternative scenarios, not guaranteed "
        "upper/lower bounds. Old orders can fill before same-boundary cancels; pending "
        "liabilities survive delayed reports. Marked terminal positions remain open. No market "
        "response, executable final exit, financing or actual venue fee/margin schedule is "
        "claimed. JSON includes fixed-fill fee sensitivity, which does not reoptimise decisions "
        "or account for fee-driven margin changes. The virtual market uses provider receive "
        "time; separate exchange-event and delayed-public-delivery clocks are not reconstructed "
        "for these scenarios, so they do not validate venue latency.",
        "",
        "## Attribution for validation-selected policies",
        "",
        "| Fill scenario | Execution edge, cents | Holding P&L, cents | Fees, cents | Net, cents |",
        "|---|---:|---:|---:|---:|",
    ]
    for mode, value in report["replay"]["validation_selection"].items():
        row = value["test"]
        lines.append(
            f"| {mode} | {row['execution_edge_cents']:.3f} | {row['holding_pnl_cents']:.3f} | "
            f"{row['fees_cents']} | {row['marked_pnl_cents']:.3f} |"
        )
    lines += [
        "",
        "Net equals execution edge plus holding P&L minus fees. The event mark used for "
        "edge is the completed fill event's midpoint; price movement is not charged twice.",
        "",
        "## Measured local performance",
        "",
        f"Local CSV reconstruction: "
        f"{report['measured_performance']['file_work']['records_per_second']:,.0f} "
        f"records/second on the recorded environment.",
        f"Single-row fitted inference p99: "
        f"{report['measured_performance']['single_row_inference_ns']['99']:,.0f} ns.",
        "These are local Python/file measurements, with decompression and allocation overhead. "
        "They are not exchange transport latency or a comparison to proprietary firms.",
        "",
        "## Evidence still required",
        "",
    ]
    lines += [f"- {item}" for item in report["remaining_evidence"]]
    return "\n".join(lines) + "\n"


def plot(report, path):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 2, figsize=(12, 8), layout="constrained")
    f = report["observational_fills"]["test"]
    axes[0, 0].bar(
        ["Fitted", "Train prior"],
        [f["brier"], f["constant_prior_brier"]],
        color=["#297d85", "#999999"],
    )
    axes[0, 0].set(title="Observed-order fills: test Brier", ylabel="Brier score (lower is better)")
    r = report["unconditional_returns"]["test"]
    axes[0, 1].bar(
        ["Fitted", "Zero"],
        [r["mae_ticks"], r["zero_forecast_mae_ticks"]],
        color=["#297d85", "#999999"],
    )
    axes[0, 1].set(title="Unconditional next-mid forecast", ylabel="Test MAE, ticks")
    policies = report["replay"]["rows"]["test"]
    names = [
        k.replace("trade_through/forecast=", "Through ").replace(
            "visible_queue/forecast=", "Queue "
        )
        for k in policies
    ]
    axes[1, 0].barh(
        names, [r["marked_pnl_cents"] / 100 for r in policies.values()], color="#297d85"
    )
    axes[1, 0].axvline(0, color="black", linewidth=0.7)
    axes[1, 0].set(title="No-impact historical scenarios", xlabel="Marked P&L, USD; open residuals")
    generated = report["fidelity"]["generated_vs_heldout"]
    diagnostics = ["spread", "imbalance", "returns"]
    for i, key in enumerate(diagnostics):
        values = [
            r["metrics"][key]["distance"]["wasserstein"] for r in generated if key in r["metrics"]
        ]
        axes[1, 1].scatter([i] * len(values), values, color="#297d85", alpha=0.7)
    axes[1, 1].set(
        xticks=range(3),
        xticklabels=diagnostics,
        title="Generated/test distances per seed",
        ylabel="Wasserstein distance; different units",
    )
    fig.suptitle("Empirical research baseline — one sample, no live trading claim")
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--figure", type=Path)
    args = parser.parse_args()
    report = read_json(args.report)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(summarize(report))
    if args.figure:
        plot(report, args.figure)
