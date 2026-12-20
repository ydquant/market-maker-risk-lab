"""The registered synthetic research programme, with explicit development/test folds."""

import json
from dataclasses import asdict, replace
from fractions import Fraction
from typing import Any

import numpy as np

from mmrl.accounting import CashLedger
from mmrl.artifacts import source_metadata
from mmrl.control import OptimalQuoter
from mmrl.core import Instrument, Side
from mmrl.economics import baseline_config
from mmrl.evaluation import expected_shortfall, paired_interval
from mmrl.exchange import Exchange
from mmrl.integrated import ResearchControls
from mmrl.markets import generate_path
from mmrl.portfolio import robust_choice
from mmrl.research_models import ExitRiskModel, evaluate_capacity, fit_recovery, solve_capacity
from mmrl.simulation import Config, Simulation
from mmrl.training import Calibration, calibrate, validate_forecasts


def compare(
    config: Config,
    baseline: str,
    candidate: str,
    seeds: tuple[int, ...],
    calibration: Calibration | None = None,
    *,
    baseline_fit: bool = True,
    candidate_fit: bool = True,
    baseline_changes: dict[str, Any] | None = None,
    candidate_changes: dict[str, Any] | None = None,
    typed: bool = False,
    baseline_controls: ResearchControls | None = None,
    candidate_controls: ResearchControls | None = None,
    baseline_quoter: dict[str, Any] | None = None,
    candidate_quoter: dict[str, Any] | None = None,
    cache: dict[Any, Any] | None = None,
) -> dict[str, Any]:
    if len(seeds) < 2 or len(set(seeds)) != len(seeds):
        raise ValueError("At least two distinct test episodes are required.")
    if calibration is not None and set(seeds) & set(calibration.seeds):
        raise ValueError("Training and test seed cohorts must be disjoint.")
    rows: dict[str, list[dict[str, Any]]] = {"baseline": [], "candidate": []}
    model_records: dict[str, Any] = {}
    for seed in seeds:
        for name, policy, changes, use_fit in [
            ("baseline", baseline, baseline_changes or {}, baseline_fit),
            ("candidate", candidate, candidate_changes or {}, candidate_fit),
        ]:
            cfg = replace(config, seed=seed, policy=policy, **changes)
            options: dict[str, Any] = {
                "risk_aversion": cfg.risk_aversion,
                "adaptive": policy == "adaptive",
                "latency_aware": policy == "latency_optimal",
                "uncertainty_weight": 1 if policy == "robust_optimal" else 0,
                "typed_uncertainty": typed and name == "candidate",
                "uniform_uncertainty": typed and name == "baseline",
            }
            options.update((baseline_quoter if name == "baseline" else candidate_quoter) or {})
            prototype = baseline_controls if name == "baseline" else candidate_controls
            controls = ResearchControls() if prototype is None else replace(prototype)
            key = (
                cfg,
                use_fit,
                id(calibration),
                json.dumps(options, sort_keys=True),
                json.dumps(controls.record(), sort_keys=True),
            )
            if cache is not None and key in cache:
                metrics, records = cache[key]
            else:
                model = OptimalQuoter(
                    calibration.forecasts if calibration is not None and use_fit else None,
                    **options,
                )
                result = Simulation(cfg, model, controls).run()
                metrics, records = result.metrics, result.models
                if cache is not None:
                    cache[key] = (metrics, records)
            model_records[name] = records
            rows[name].append({"seed": seed, "config": asdict(cfg), **metrics})
    a = [r["net_pnl_cents"] for r in rows["candidate"]]
    b = [r["net_pnl_cents"] for r in rows["baseline"]]
    mean, lo, hi = paired_interval(a, b)
    return {
        "environment": "interactive_synthetic",
        "primary": "paired net P&L difference",
        "mean_difference_cents": mean,
        "paired_95_interval_cents": [lo, hi],
        "baseline_es_975_cents": expected_shortfall(-np.asarray(b)),
        "candidate_es_975_cents": expected_shortfall(-np.asarray(a)),
        "rows": rows,
        "models": model_records,
        "participation_matched": False,
        "empirical_evidence": False,
    }


def exit_study(train_seed: int = 0, test_seed: int = 1000, samples: int = 400) -> dict[str, Any]:
    def dataset(seed: int) -> tuple[np.ndarray[Any, Any], ...]:
        rng = np.random.default_rng(seed)
        x = rng.uniform(0.2, 2, size=(samples, 2))
        duration = rng.exponential(x[:, 0] / x[:, 1])
        censor = np.full(samples, 2.0)
        completed = duration <= censor
        losses = x[:, 0] * (1 + np.minimum(duration, 5)) + np.minimum(
            abs(rng.normal(size=samples)) * 0.3, 1
        )
        # Admission-time state determines the bound; no future censored loss enters it.
        loss_bound = np.where(completed, losses, 6 * x[:, 0] + 1)
        return x, np.minimum(duration, censor), completed, loss_bound, losses

    x, t, done, bounds, _ = dataset(train_seed)
    model = ExitRiskModel().fit(x, t, done, bounds)
    tx, _, _, _, losses = dataset(test_seed)
    predicted = np.array([model.predict(row, 1.0).loss_es for row in tx])
    count = max(1, samples // 3)
    advanced = np.argsort(predicted)[:count]
    # Stronger baseline than fixed size: inventory divided by visible liquidity.
    simple = np.argsort(tx[:, 0] / tx[:, 1])[:count]
    return {
        "environment": "censored_exit_episodes",
        "train_seed": train_seed,
        "test_seed": test_seed,
        "samples": samples,
        "matched_admissions": count,
        "baseline_exit_loss_es": expected_shortfall(losses[simple]),
        "candidate_exit_loss_es": expected_shortfall(losses[advanced]),
        "definition": (
            "Synthetic exit losses; censored training outcomes use "
            "state-based bounds from a declared five-unit loss horizon."
        ),
        "novelty_verified": False,
    }


def recovery_study(samples: int = 400) -> dict[str, Any]:
    def dataset(seed: int) -> tuple[np.ndarray[Any, Any], ...]:
        rng = np.random.default_rng(seed)
        x = rng.uniform(-1, 1, size=(samples, 2))
        hazard = np.exp(0.5 + x[:, 0] - 0.5 * x[:, 1])
        durations = rng.exponential(1 / hazard)
        censor = rng.uniform(0.5, 2, size=samples)
        return x, np.minimum(durations, censor), durations <= censor, durations

    x, t, event, _ = dataset(0)
    model = fit_recovery(x, t, event)
    tx, _, _, actual = dataset(1000)
    probabilities = model.probability(tx, 1)
    base = -np.expm1(-event.sum() / t.sum())
    target = (actual <= 1).astype(float)
    # A matched-activity recovery schedule: resume in the most likely third of episodes.
    count = max(1, samples // 3)
    chosen = np.argsort(-probabilities)[:count]
    baseline = np.argsort(-tx[:, 0])[:count]
    return {
        "environment": "censored_recovery_episodes",
        "train_seed": 0,
        "test_seed": 1000,
        "baseline_brier": float(np.mean((base - target) ** 2)),
        "candidate_brier": float(np.mean((probabilities - target) ** 2)),
        "matched_resumptions": count,
        "baseline_false_recovery_rate": float(1 - target[baseline].mean()),
        "candidate_false_recovery_rate": float(1 - target[chosen].mean()),
        "coefficients": model.coefficients.tolist(),
        "definition": "A survival/calibration study; these scores are not trading P&L.",
    }


def capacity_study(episodes: int = 200) -> dict[str, Any]:
    if episodes < 2:
        raise ValueError("At least two capacity episodes are required.")
    solution = solve_capacity()
    a = [evaluate_capacity(solution, seed, True) for seed in range(1000, 1000 + episodes)]
    b = [evaluate_capacity(solution, seed, False) for seed in range(1000, 1000 + episodes)]
    difference, lo, hi = paired_interval(a, b)
    return {
        "environment": "finite_state_capacity_control",
        "episodes": episodes,
        "mean_utility_difference": difference,
        "paired_95_interval": [lo, hi],
        "dynamic_mean_utility": float(np.mean(a)),
        "static_mean_utility": float(np.mean(b)),
        "bellman_initial_value": float(solution.values[0, solution.limit, solution.capacity, 0]),
        "rows": {"dynamic": a, "static": b},
        "units": "spread reward minus hedge cost, inventory penalty and terminal exit cost",
    }


def shared_hedge_study() -> dict[str, Any]:
    targets = [7, -5, 3, -2]
    outputs = {}
    for mode, orders in [("independent", targets), ("shared", [sum(targets)])]:
        instrument = Instrument("H")
        book = Exchange([instrument])
        account = CashLedger(1_000_000, {"H": instrument}, allow_short=True)
        book.submit("bid", "external-bid", "H", Side.BUY, 99, 1000, 0)
        book.submit("ask", "external-ask", "H", Side.SELL, 101, 1000, 0)
        volume = 0
        for i, quantity in enumerate(orders):
            side = Side.BUY if quantity > 0 else Side.SELL
            _, fills = book.submit(
                f"hedge-{i}",
                "mm",
                "H",
                side,
                102 if quantity > 0 else 98,
                abs(quantity),
                i + 1,
                ioc=True,
            )
            for fill in fills:
                if fill.owner == "mm":
                    account.apply(fill, fill.quantity)
                    volume += fill.quantity
        outputs[mode] = {
            "net_position": account.positions["H"],
            "volume": volume,
            "net_pnl_cents": float(account.equity({"H": Fraction(100)}) - 1_000_000),
            "fees_cents": account.fees,
        }
    return {
        "environment": "shared_execution_hedge_cost_fixture",
        "targets": targets,
        "results": outputs,
        "definition": (
            "Same final hedge and finite book; consolidation avoids offsetting external orders."
        ),
    }


def run_program(
    steps: int = 500,
    train_episodes: int = 8,
    test_episodes: int = 6,
    progress: Any = None,
    test_seed_start: int = 90000,
) -> dict[str, Any]:
    if min(train_episodes, test_episodes) < 2 or train_episodes > 64 or test_episodes > 256:
        raise ValueError(
            "Use 2-64 training and 2-256 test episodes to preserve reserved seed folds."
        )
    provenance = source_metadata()
    note = progress or (lambda _: None)
    note("Calibrating four forecast families and executable exit/recovery labels")
    calibration = calibrate(tuple(range(30000, 30000 + train_episodes)), steps)
    seeds = tuple(range(test_seed_start, test_seed_start + test_episodes))
    reserved = (
        set(calibration.seeds)
        | {seed + 100000 for seed in calibration.seeds}
        | {40000, 40001, 70000, 70001}
    )
    if set(seeds) & reserved:
        raise ValueError("Evaluation episodes overlap a fitting or selection cohort.")
    config = baseline_config(steps)
    studies: dict[str, Any] = {}
    cache: dict[Any, Any] = {}

    def evaluate(identifier: str, cfg: Config, a: str, b: str, **kwargs: Any) -> None:
        note("Running " + identifier.upper())
        studies[identifier] = compare(cfg, a, b, seeds, calibration, cache=cache, **kwargs)

    evaluate("e01", config, "baseline", "adaptive")
    evaluate("e02", config, "optimal", "optimal", baseline_fit=False)
    evaluate("e03", config, "optimal", "latency_optimal")
    validation = []
    candidates = [0.01, 0.03, 0.1]
    for risk in candidates:
        scores = []
        for family in ["clustered", "thin"]:
            report = compare(
                replace(config, market_family=family, risk_aversion=risk),
                "robust_optimal",
                "robust_optimal",
                (40000, 40001),
                calibration,
                cache=cache,
            )
            scores.append(float(np.mean([r["net_pnl_cents"] for r in report["rows"]["candidate"]])))
        validation.append(scores)
    selected = robust_choice(validation)
    evaluate(
        "e04",
        replace(config, market_family="jump", volatility=0.7, stress=True),
        "optimal",
        "robust_optimal",
        candidate_changes={"risk_aversion": candidates[selected]},
    )
    studies["e04"]["selection"] = {
        "validation_seeds": [40000, 40001],
        "candidates": candidates,
        "development_scenarios": ["clustered", "thin"],
        "payoffs": validation,
        "selected": selected,
    }
    ratio = float(calibration.covariance[0, 1] / calibration.covariance[1, 1])
    pair = replace(
        config, symbols=("A", "B"), quote_secondary=False, volatility=0.7, initial_inventory=(6, 0)
    )
    evaluate(
        "e05", pair, "optimal", "optimal", candidate_changes={"hedge": True, "hedge_ratio": ratio}
    )
    evaluate("e06", config, "optimal", "queue_optimal")
    portfolio = replace(config, symbols=("A", "B", "C"), correlation=0.5)
    evaluate("p01", portfolio, "optimal", "optimal", candidate_changes={"coordinated": True})
    evaluate(
        "p02",
        portfolio,
        "optimal",
        "optimal",
        baseline_changes={"coordinated": True},
        candidate_changes={"coordinated": True, "scenario_allocation": True},
    )
    studies["p03"] = shared_hedge_study()
    evaluate(
        "p04",
        replace(portfolio, stress=True, market_family="thin", volatility=0.7),
        "optimal",
        "optimal",
        baseline_changes={"coordinated": True},
        candidate_changes={"coordinated": True, "scenario_allocation": True},
    )
    evaluate(
        "r01",
        config,
        "optimal",
        "optimal",
        candidate_controls=ResearchControls(exit_model=calibration.exit_model),
    )
    studies["r01"]["reference"] = exit_study()
    studies["r02"] = {
        "coupled": compare(
            replace(config, market_family="jump", volatility=0.7),
            "optimal",
            "latency_optimal",
            seeds,
            calibration,
            cache=cache,
        ),
        "shifted_coupling": compare(
            replace(config, market_family="jump", volatility=0.7, coupled_stress=False),
            "optimal",
            "latency_optimal",
            seeds,
            calibration,
            cache=cache,
        ),
        "factor_marginals_match": bool(
            np.array_equal(
                np.sort(generate_path(42, 500, 1, 0, "clustered", True).depth),
                np.sort(generate_path(42, 500, 1, 0, "clustered", False).depth),
            )
        ),
    }
    evaluate(
        "r03",
        replace(
            config,
            order_size=2,
            symbols=("A", "B"),
            quote_secondary=False,
            hedge=True,
            hedge_ratio=ratio,
        ),
        "robust_optimal",
        "robust_optimal",
        typed=True,
    )
    evaluate(
        "r04",
        replace(config, stress=True),
        "optimal",
        "optimal",
        baseline_controls=ResearchControls(recovery_mode="cooldown"),
        candidate_controls=ResearchControls(
            recovery_model=calibration.recovery_model, recovery_mode="learned"
        ),
    )
    studies["r04"]["reference"] = recovery_study()
    capacity = solve_capacity(hedge_cost=2, terminal_cost=3)
    evaluate(
        "r05",
        replace(
            config, symbols=("A", "B"), hedge=True, quote_secondary=False, initial_inventory=(3, 0)
        ),
        "baseline",
        "baseline",
        baseline_changes={"capacity_policy": "static"},
        candidate_changes={"capacity_policy": "dynamic"},
        baseline_controls=ResearchControls(capacity=capacity),
        candidate_controls=ResearchControls(capacity=capacity),
    )
    studies["r05"]["reference"] = capacity_study()
    note("Running development frontiers and latency sweep")
    frontier = development_frontier(config, calibration)
    delay_sweep = {
        str(delay): compare(
            replace(
                config, feed_delay=delay, order_delay=delay, cancel_delay=delay, report_delay=delay
            ),
            "optimal",
            "latency_optimal",
            (40000, 40001),
            calibration,
            cache=cache,
        )
        for delay in [0, 0.1, 1, 10, 100]
    }
    note("Evaluating selected control interactions")
    interactions = {}
    designs: dict[str, tuple[Config, list[tuple[str, bool, dict[str, Any], dict[str, Any]]]]] = {
        "inventory_queue": (
            config,
            [
                ("optimal", True, {}, {}),
                ("optimal", True, {}, {"adaptive": True}),
                ("queue_optimal", True, {}, {}),
                ("queue_optimal", True, {}, {"adaptive": True}),
            ],
        ),
        "forecasts_latency": (
            config,
            [
                ("optimal", False, {}, {}),
                ("optimal", True, {}, {}),
                ("latency_optimal", False, {}, {}),
                ("latency_optimal", True, {}, {}),
            ],
        ),
        "inventory_hedging": (
            pair,
            [
                ("optimal", True, {}, {}),
                ("optimal", True, {}, {"adaptive": True}),
                ("optimal", True, {"hedge": True, "hedge_ratio": ratio}, {}),
                ("optimal", True, {"hedge": True, "hedge_ratio": ratio}, {"adaptive": True}),
            ],
        ),
    }
    for name, (cfg, cases) in designs.items():
        cells = []
        for policy, fitted, changes, options in cases:
            report = compare(
                replace(cfg, **changes),
                policy,
                policy,
                seeds,
                calibration,
                baseline_fit=fitted,
                candidate_fit=fitted,
                baseline_quoter=options,
                candidate_quoter=options,
                cache=cache,
            )
            cells.append(
                {"rows": report["rows"]["baseline"], "models": report["models"]["baseline"]}
            )
        values = np.array([[r["net_pnl_cents"] for r in cell["rows"]] for cell in cells])
        effect = values[3] - values[1] - values[2] + values[0]
        mean, low, high = paired_interval(effect, np.zeros(len(seeds)))
        interactions[name] = {
            "cell_order": ["00", "10", "01", "11"],
            "cells": cells,
            "mean_interaction_cents": mean,
            "paired_95_interval": [low, high],
            "per_seed": effect.tolist(),
        }
    note("Evaluating full regime matrix")
    regimes = {}
    regime_cases: dict[str, dict[str, Any]] = {
        "quiet": {"volatility": 0.0, "informed_fraction": 0.0},
        "ordinary": {},
        "jump": {
            "market_family": "jump",
            "volatility": 0.7,
            "informed_fraction": 1.0,
            "background_takes": True,
        },
        "thin": {"market_family": "thin", "volatility": 0.7, "stress": True},
    }
    for name, changes in regime_cases.items():
        regimes[name] = compare(
            replace(config, **changes), "baseline", "optimal", seeds, calibration, cache=cache
        )
    note("Checking forecast calibration on independent episodes")
    forecasts = validate_forecasts(calibration, (70000, 70001), steps)
    if source_metadata()["package_source_sha256"] != provenance["package_source_sha256"]:
        raise ValueError("Source changed during the study. Re-run the frozen package.")
    return {
        "version": source_metadata()["version"],
        "provenance": provenance,
        "environment": "synthetic_only",
        "empirical_calibration": False,
        "training_seeds": list(calibration.seeds),
        "validation_seeds": [40000, 40001],
        "test_seeds": list(seeds),
        "calibration": {
            "orders": calibration.order_examples,
            "fills": calibration.filled_examples,
            "family": calibration.family,
            "training_config": None
            if calibration.training_config is None
            else asdict(calibration.training_config),
            "covariance": calibration.covariance.tolist(),
            "models": calibration.forecasts.record(),
            "auxiliary_counts": calibration.auxiliary_counts,
            "exit_model": None
            if calibration.exit_model is None
            else calibration.exit_model.record(),
            "recovery_model": None
            if calibration.recovery_model is None
            else calibration.recovery_model.record(),
        },
        "studies": studies,
        "development_frontier": frontier,
        "development_latency_sweep_ms": delay_sweep,
        "regime_matrix": regimes,
        "interactions": interactions,
        "forecast_validation": forecasts,
        "limitations": [
            "Synthetic assumptions are declared, not empirically calibrated.",
            "All test seeds retained. No guarantee of profit in every market.",
            "Finite-state capacity policy is a reference approximation in the full exchange.",
            "Activity mismatch and incomplete exits remain explicit.",
        ],
    }


def development_frontier(config: Config, calibration: Calibration) -> dict[str, Any]:
    points = []
    for size in [1, 2]:
        for risk in [0.01, 0.1]:
            report = compare(
                replace(config, order_size=size, risk_aversion=risk),
                "linear",
                "optimal",
                (40000, 40001),
                calibration,
            )
            for name in ["baseline", "candidate"]:
                rows = report["rows"][name]
                points.append(
                    {
                        "model": name,
                        "size": size,
                        "risk_aversion": risk,
                        "mean_pnl_cents": float(np.mean([r["net_pnl_cents"] for r in rows])),
                        "inventory_unit_seconds": float(
                            np.mean([r["inventory_unit_seconds"] for r in rows])
                        ),
                        "quoted_notional_cent_seconds": float(
                            np.mean([r["quoted_notional_cent_seconds"] for r in rows])
                        ),
                        "rows": rows,
                    }
                )
    matched = []
    baseline = [p for p in points if p["model"] == "baseline"]
    for point in [p for p in points if p["model"] == "candidate"]:
        closest = min(
            baseline,
            key=lambda p: abs(
                p["quoted_notional_cent_seconds"] - point["quoted_notional_cent_seconds"]
            ),
        )
        difference = abs(
            closest["quoted_notional_cent_seconds"] - point["quoted_notional_cent_seconds"]
        ) / max(1, closest["quoted_notional_cent_seconds"])
        matched.append(
            {
                "candidate_size": point["size"],
                "candidate_risk": point["risk_aversion"],
                "activity_mismatch": difference,
                "comparable_within_10pct": difference <= 0.1,
            }
        )
    return {
        "selection_seeds": [40000, 40001],
        "points": points,
        "activity_matching": matched,
        "final_test_selection": False,
        "definition": "Development sweeps; unmatched activity is explicit.",
    }
