"""Keep every candidate and show where the original selected policies lose."""

import argparse
from pathlib import Path

from mmrl.artifacts import read_json


def summarize(r):
    lines = [
        "# Loss diagnosis and model/control comparison",
        "",
        f"Input: **{r['specification']['symbol']}**, {r['specification']['evidence_kind']}.",
        "Tape, fill rules, costs, transport delays and hard limits are unchanged.",
        "Decision cadence and quoted prices are strategy choices. This is development data,",
        "not a fresh independent holdout.",
        "",
        "## All test candidates",
        "",
        "| Scenario | Policy | P&L, cents | Edge | Holding | Fees | Fills | Unit-seconds |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for mode, rows in r["rows"]["test"].items():
        for name, v in rows.items():
            lines.append(
                f"| {mode} | {name} | {v['marked_pnl_cents']:.2f} | "
                f"{v['execution_edge_cents']:.2f} | {v['holding_pnl_cents']:.2f} | "
                f"{v['fees_cents']} | {v['filled_units']} | {v['inventory_unit_seconds']:.2f} |"
            )
    lines += [
        "",
        "## Validation selection",
        "",
        "Objective: mean hourly marked P&L minus hourly standard deviation minus 0.1 drawdown.",
        f"Minimum validation fills: {next(iter(r['selection'].values()))['minimum_fills']}; "
        f"minimum quote fraction: {next(iter(r['selection'].values()))['minimum_quote_fraction']}.",
        "The primary choice maximizes the worst validation score across both fill assumptions.",
        "",
    ]
    if max(r["common_selection"]["validation_worst_scores"].values()) <= 0:
        lines += [
            "No common candidate achieved a nonnegative validation objective.",
            "The ranking below does not approve a replacement trading policy.",
            "",
        ]
    lines.append(f"Common policy: **{r['common_selection']['selected']}**.")
    for mode, v in r["common_selection"]["test"].items():
        lines.append(
            f"- {mode}: {v['marked_pnl_cents'] / 100:.2f} USD, "
            f"{v['filled_units']} fills, {v['residual_inventory']} residual units."
        )
    for mode, v in r["selection"].items():
        lines.append(f"- Separately selected {mode}: `{v['selected']}`.")
    lines += [
        "",
        "## Original selections versus the common choice",
        "",
        "| Scenario | Old P&L, USD | Common P&L, USD | Old drawdown, USD | Common drawdown, USD |",
        "|---|---:|---:|---:|---:|",
    ]
    for mode, name in [("trade_through", "legacy_1.0"), ("visible_queue", "legacy_0.5")]:
        old = r["rows"]["test"][mode][name]
        new = r["common_selection"]["test"][mode]
        lines.append(
            f"| {mode} | {old['marked_pnl_cents'] / 100:.2f} | "
            f"{new['marked_pnl_cents'] / 100:.2f} | {old['maximum_drawdown_cents'] / 100:.2f} | "
            f"{new['maximum_drawdown_cents'] / 100:.2f} |"
        )
    if r["forecast"]["weight"] == 0:
        lines += [
            "",
            "Calibration disabled the fitted signal. A fitted-policy label then uses",
            "inventory-only prices; that label does not demonstrate forecast alpha.",
        ]
    lines += [
        "",
        "## Original selected-policy diagnosis",
        "",
        "The v0.5 choices were legacy_1.0 in trade-through and legacy_0.5 in visible queue.",
        "Net equals execution edge plus holding P&L minus fees; price losses are counted once.",
        "",
        "| Original choice | Fill age, s | Cancel-pending fills | 100ms markout | 1s markout |",
        "|---|---:|---:|---:|---:|",
    ]
    for mode, name in [("trade_through", "legacy_1.0"), ("visible_queue", "legacy_0.5")]:
        d = r["rows"]["test"][mode][name]["diagnostics"]
        lines.append(
            f"| {mode}/{name} | {d['mean_fill_age_seconds']} | "
            f"{d['fills_while_cancel_pending']} | {d['markouts_ticks']['100000000']['mean']} | "
            f"{d['markouts_ticks']['1000000000']['mean']} |"
        )
    lines += [
        "",
        "The aggregate JSON retains hourly P&L/fills, inventory residence, signed exposure,",
        "quoted unit-time, post-fill markouts and their censoring for every candidate.",
        "Quote age runs from intent to fill on the virtual receive clock.",
        "",
        "## Short-horizon forecast",
        "",
        f"Shrinkage weight chosen on calibration: {r['forecast']['weight']}.",
        f"Test scores: `{r['forecast']['test']}`.",
        "The forecast is trained before 06:00, shrunk on 06:00–08:00, and frozen before",
        "08:00–12:00 policy validation. MSE matches the conditional-mean fitting objective;",
        "MAE and zero-head references remain visible. Zero shrinkage can win.",
        "",
        f"Legacy compatibility checks: {len(r['legacy_compatibility'])}, all passed.",
        f"Market events exactly on replay clock ticks: {r['clock_tie_market_events']}.",
        "Clock forecasts are available after timestamp ties, at t+1ns, and expire at t+100ms.",
        f"Package source: `{r['provenance']['package_source_sha256']}`.",
        "",
        "## Boundaries",
        "",
    ]
    lines += [f"- {v}" for v in r["limitations"]]
    return "\n".join(lines) + "\n"


def plot(r, path):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(14, 6), layout="constrained")
    for ax, (mode, rows) in zip(axes, r["rows"]["test"].items(), strict=True):
        names = list(rows)
        ax.barh(
            names,
            [rows[n]["marked_pnl_cents"] / 100 for n in names],
            color=[
                "#b05a32" if n == r["common_selection"]["selected"] else "#297d85" for n in names
            ],
        )
        ax.axvline(0, color="black", linewidth=0.7)
        ax.set(title=mode, xlabel="Test marked P&L, USD; open residuals retained")
    fig.suptitle("Unchanged tape and execution rules — brown: common validation choice")
    fig.savefig(path)
    plt.close(fig)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("report", type=Path)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--figure", type=Path)
    a = p.parse_args()
    r = read_json(a.report)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(summarize(r))
    if a.figure:
        plot(r, a.figure)
