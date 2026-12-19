"""The registered synthetic research programme, with explicit development/test folds."""

from dataclasses import asdict, replace
from fractions import Fraction
from typing import Any

import numpy as np

from mmrl.accounting import CashLedger
from mmrl.artifacts import source_metadata
from mmrl.control import OptimalQuoter
from mmrl.core import Instrument, Side
from mmrl.evaluation import expected_shortfall, paired_interval
from mmrl.exchange import Exchange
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
            model = OptimalQuoter(
                calibration.forecasts if calibration is not None and use_fit else None,
                risk_aversion=cfg.risk_aversion,
                adaptive=policy == "adaptive",
                latency_aware=policy == "latency_optimal",
                uncertainty_weight=1 if policy == "robust_optimal" else 0,
                typed_uncertainty=typed and name == "candidate",
            )
            result = Simulation(cfg, model).run()
            model_records[name] = result.models
            rows[name].append({"seed": seed, "config": asdict(cfg), **result.metrics})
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
    steps: int = 500, train_episodes: int = 8, test_episodes: int = 6
) -> dict[str, Any]:
    if min(train_episodes, test_episodes) < 2 or train_episodes > 64 or test_episodes > 256:
        raise ValueError(
            "Use 2-64 training and 2-256 test episodes to preserve the reserved seed folds."
        )
    calibration = calibrate(tuple(range(train_episodes)), steps)
    seeds = tuple(range(1000, 1000 + test_episodes))
    config = Config(steps=steps, market_family="jump", variable_latency=True)
    studies: dict[str, Any] = {}
    studies["e01"] = compare(config, "linear", "adaptive", seeds, calibration)
    studies["e02"] = compare(config, "optimal", "optimal", seeds, calibration, baseline_fit=False)
    studies["e03"] = compare(config, "optimal", "latency_optimal", seeds, calibration)
    validation = []
    candidates = [0.01, 0.03, 0.1]
    for risk in candidates:
        scores = []
        for family in ["clustered", "thin"]:
            runs = [
                Simulation(
                    replace(
                        config,
                        policy="robust_optimal",
                        market_family=family,
                        seed=seed,
                        risk_aversion=risk,
                    ),
                    OptimalQuoter(calibration.forecasts, risk_aversion=risk, uncertainty_weight=1),
                )
                .run()
                .metrics["net_pnl_cents"]
                for seed in [100, 101]
            ]
            scores.append(float(np.mean(runs)))
        validation.append(scores)
    selected = robust_choice(validation)
    studies["e04"] = compare(
        replace(config, stress=True),
        "optimal",
        "robust_optimal",
        seeds,
        calibration,
        candidate_changes={"risk_aversion": candidates[selected]},
    )
    studies["e04"]["selection"] = {
        "validation_seeds": [100, 101],
        "candidates": candidates,
        "development_scenarios": ["clustered", "thin"],
        "payoffs": validation,
        "selected": selected,
    }
    ratio = float(calibration.covariance[0, 1] / calibration.covariance[1, 1])
    pair = replace(config, symbols=("A", "B"), quote_secondary=False)
    studies["e05"] = compare(
        pair,
        "optimal",
        "optimal",
        seeds,
        calibration,
        candidate_changes={"hedge": True, "hedge_ratio": ratio},
    )
    studies["e06"] = compare(config, "optimal", "queue_optimal", seeds, calibration)
    portfolio = replace(config, symbols=("A", "B", "C"), correlation=0.5)
    studies["p01"] = compare(
        portfolio, "optimal", "optimal", seeds, calibration, candidate_changes={"coordinated": True}
    )
    studies["p02"] = compare(
        portfolio,
        "optimal",
        "optimal",
        seeds,
        calibration,
        baseline_changes={"coordinated": True},
        candidate_changes={"coordinated": True, "scenario_allocation": True},
    )
    studies["p03"] = shared_hedge_study()
    studies["p04"] = compare(
        replace(portfolio, stress=True, market_family="thin"),
        "optimal",
        "optimal",
        seeds,
        calibration,
        baseline_changes={"coordinated": True},
        candidate_changes={"coordinated": True, "scenario_allocation": True},
    )
    studies["r01"] = exit_study()
    coupled = compare(
        replace(config, coupled_stress=True), "optimal", "latency_optimal", seeds, calibration
    )
    independent = compare(
        replace(config, coupled_stress=False), "optimal", "latency_optimal", seeds, calibration
    )
    path_a = generate_path(42, 500, 1, 0, "clustered", True)
    path_b = generate_path(42, 500, 1, 0, "clustered", False)
    studies["r02"] = {
        "coupled": coupled,
        "shifted_coupling": independent,
        "factor_marginals_match": bool(
            np.array_equal(np.sort(path_a.depth), np.sort(path_b.depth))
            and np.array_equal(path_a.delay, path_b.delay)
        ),
        "definition": (
            "Circular depth shift preserves empirical marginals and circular persistence."
        ),
    }
    studies["r03"] = compare(
        config, "robust_optimal", "robust_optimal", seeds, calibration, typed=True
    )
    studies["r04"] = recovery_study()
    studies["r05"] = capacity_study()
    frontier = development_frontier(config, calibration)
    delay_sweep = {
        str(delay): compare(
            replace(
                config, feed_delay=delay, order_delay=delay, cancel_delay=delay, report_delay=delay
            ),
            "optimal",
            "latency_optimal",
            (100, 101),
            calibration,
        )
        for delay in [0, 0.1, 1, 10, 100]
    }
    forecast_validation = validate_forecasts(calibration, (2000, 2001), steps)
    return {
        "version": "0.2.0",
        "provenance": source_metadata(),
        "environment": "synthetic_only",
        "empirical_calibration": False,
        "training_seeds": list(calibration.seeds),
        "validation_seeds": [100, 101],
        "test_seeds": list(seeds),
        "calibration": {
            "orders": calibration.order_examples,
            "fills": calibration.filled_examples,
            "family": calibration.family,
            "covariance": calibration.covariance.tolist(),
            "models": calibration.forecasts.record(),
        },
        "studies": studies,
        "development_frontier": frontier,
        "development_latency_sweep_ms": delay_sweep,
        "forecast_validation": forecast_validation,
        "limitations": [
            "No empirical data or live-performance claim.",
            "Finite-action optimality is conditional on the specified models.",
            "Test episodes are short; tail estimates are exploratory.",
            "Activity is reported; frontier matching requires the explicit size/threshold sweeps.",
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
                (100, 101),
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
        "selection_seeds": [100, 101],
        "points": points,
        "activity_matching": matched,
        "final_test_selection": False,
        "definition": "Development sweeps; unmatched activity is explicit.",
    }
