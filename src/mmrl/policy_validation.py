"""Session-level selection and simultaneous evaluation of a frozen controller."""

from collections.abc import Mapping
from typing import Any

import numpy as np

from mmrl.evaluation import expected_shortfall


def activity_ok(candidate: list[dict[str, Any]], reference: list[dict[str, Any]]) -> bool:
    if not candidate or len(candidate) != len(reference):
        raise ValueError("Compare complete matched session lists.")
    if not all(
        np.isfinite(r[k]) and r[k] >= 0
        for r in candidate + reference
        for k in ["filled_units", "quoted_notional_cent_seconds"]
    ):
        raise ValueError("Activity measurements must be finite and nonnegative.")
    return all(
        sum(float(r[key]) for r in candidate) >= fraction * sum(float(r[key]) for r in reference)
        for key, fraction in [("filled_units", 0.75), ("quoted_notional_cent_seconds", 0.5)]
    )


def select_development(
    rows: Mapping[str, Mapping[str, list[dict[str, Any]]]],
    candidates: list[str],
) -> dict[str, Any]:
    """One fixed menu; use the worst regime against the competitive reference."""
    if not rows or not candidates or len(set(candidates)) != len(candidates):
        raise ValueError("Declare regimes and a nonempty distinct development menu.")
    scores: dict[str, float] = {}
    for name in candidates:
        regime_scores = []
        for policies in rows.values():
            a, b = policies[name], policies["competitive"]
            if [r["seed"] for r in a] != [r["seed"] for r in b]:
                raise ValueError("Development comparisons require matching session order.")
            if not activity_ok(a, b):
                break
            gain = np.array([r["net_pnl_cents"] for r in a]) - np.array(
                [r["net_pnl_cents"] for r in b]
            )
            risk = np.mean([r["maximum_drawdown_cents"] for r in a])
            if not np.isfinite(gain).all() or not np.isfinite(risk) or risk < 0:
                raise ValueError("Development results must be finite with nonnegative drawdown.")
            regime_scores.append(float(gain.mean() - gain.std() / 2 - 0.05 * risk))
        if len(regime_scores) == len(rows):
            scores[name] = min(regime_scores)
    return dict(
        selected=max(scores, key=lambda n: scores[n]) if scores else None,
        scores=scores,
        objective="Worst-regime paired mean P&L gain - 0.5 SD of gain - 0.05 mean drawdown",
        activity="At least 75% filled units and 50% quote notional-time in every regime",
        promotion_approved=False,
    )


def validate_frozen(
    rows: Mapping[str, Mapping[str, list[dict[str, Any]]]],
    selected: str,
    references: tuple[str, ...] = (
        "competitive",
        "original_fitted",
        "linear_same_data",
        "linear_deployment_data",
    ),
    *,
    resamples: int = 20000,
) -> dict[str, Any]:
    """Bonferroni-adjusted paired session bootstrap; no selection on evaluation rows."""
    if not rows or not references or selected in references or resamples < 100:
        raise ValueError("A distinct frozen candidate, regimes and enough resamples are required.")
    comparisons: dict[str, Any] = {}
    reference_checks = dict.fromkeys(references, True)
    positive_gain = dict.fromkeys(references, True)
    # One family contains all regime/reference gain tests and regime profitability tests.
    count = len(rows) * (len(references) + 1)
    tail = 0.05 / (2 * count)
    approved = True
    all_seeds: list[int] | None = None
    for regime, policies in rows.items():
        candidate = policies[selected]
        seeds = [r["seed"] for r in candidate]
        if len(seeds) < 20 or len(set(seeds)) != len(seeds):
            raise ValueError("At least 20 distinct whole sessions are required per regime.")
        if all_seeds is not None and seeds != all_seeds:
            raise ValueError("Regimes must retain the complete same declared seed list.")
        all_seeds = seeds
        pnl = np.array([r["net_pnl_cents"] for r in candidate], float)
        if not np.isfinite(pnl).all():
            raise ValueError("Every session result must be finite.")
        rng = np.random.default_rng(42)
        indices = rng.integers(len(seeds), size=(resamples, len(seeds)))
        absolute = np.quantile(pnl[indices].mean(axis=1), [tail, 1 - tail]).tolist()
        regime_result: dict[str, Any] = dict(
            candidate_mean_cents=float(pnl.mean()),
            simultaneous_profit_interval_cents=absolute,
            comparisons={},
        )
        approved &= absolute[0] > 0
        for reference in references:
            baseline = policies[reference]
            if [r["seed"] for r in baseline] != seeds:
                raise ValueError("Every comparator must retain the exact paired seed order.")
            b = np.array([r["net_pnl_cents"] for r in baseline], float)
            delta = pnl - b
            if not np.isfinite(delta).all():
                raise ValueError("Every paired result must be finite.")
            low, high = np.quantile(delta[indices].mean(axis=1), [tail, 1 - tail])
            active = activity_ok(candidate, baseline) if reference == "competitive" else True
            drawdown = float(np.mean([r["maximum_drawdown_cents"] for r in candidate]))
            baseline_drawdown = float(np.mean([r["maximum_drawdown_cents"] for r in baseline]))
            es = expected_shortfall(-pnl)
            baseline_es = expected_shortfall(-b)
            # Risk limits are predeclared practical checks, not confidence bounds on tails.
            risk_ok = drawdown <= 1.1 * baseline_drawdown + 1 and es <= baseline_es + 1
            passed = bool(low > 0 and active and risk_ok)
            reference_checks[reference] &= passed and absolute[0] > 0
            positive_gain[reference] &= bool(low > 0 and absolute[0] > 0)
            approved &= passed
            regime_result["comparisons"][reference] = dict(
                paired_mean_gain_cents=float(delta.mean()),
                simultaneous_interval_cents=[float(low), float(high)],
                activity_ok=active,
                candidate_mean_drawdown_cents=drawdown,
                reference_mean_drawdown_cents=baseline_drawdown,
                candidate_es_975_cents=es,
                reference_es_975_cents=baseline_es,
                descriptive_risk_limits_ok=risk_ok,
                passed=passed,
            )
        comparisons[regime] = regime_result
    return dict(
        selected=selected,
        promotion_approved=bool(approved),
        comparisons=comparisons,
        full_checks_by_reference=reference_checks,
        positive_pnl_gain_by_reference=positive_gain,
        bootstrap_resamples=resamples,
        confidence_family_tests=count,
        individual_tail_probability=tail,
        scope="Declared synthetic generators and finite sessions; not empirical/live validation.",
        limitations=[
            "Bootstrap intervals are approximate, not distribution-free guarantees",
            "Tail and drawdown limits are descriptive finite-sample checks",
            "Regimes share seeds; Bonferroni does not require independent comparisons",
            "All selected-policy rows are retained; no early stopping or replacement winner",
        ],
    )
