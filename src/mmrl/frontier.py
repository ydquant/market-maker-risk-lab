"""Declared synthetic experiments prompted by Market Maker Fundamentals.

Every experiment uses actual exchange executions. Controlled impact/learning
references have separate units and are never reported as account profits.
"""

from bisect import bisect_right
from collections.abc import Callable
from dataclasses import asdict, replace
from typing import Any

import numpy as np

from mmrl.artifacts import source_metadata
from mmrl.benchmarks import (
    QuoteMDP,
    compare_distributions,
    learn_quote_mdp,
    pareto_front,
    sequence_statistics,
)
from mmrl.derivatives import OptionsSettings, OptionsSimulation, options_example
from mmrl.economics import baseline_config
from mmrl.evaluation import expected_shortfall, paired_interval
from mmrl.numerics import run_numerics
from mmrl.simulation import Config, Result, Simulation
from mmrl.training import calibrate


def fill_markouts(result: Result, horizons_ms: tuple[int, ...] = (1, 20, 100)) -> dict[str, Any]:
    """World-sampled external marks, without extending censored horizons."""
    output = {}
    for horizon in horizons_ms:
        if type(horizon) is not int or horizon < 1:
            raise ValueError("Markout horizons must be positive milliseconds.")
        values = []
        groups: dict[str, list[float]] = {"low_imbalance": [], "middle": [], "high_imbalance": []}
        for fill in result.fills:
            history = [(t, p) for t, symbol, p in result.market_marks if symbol == fill["symbol"]]
            target = fill["timestamp"] + horizon * 1000000
            if not history or target > history[-1][0]:
                continue
            index = bisect_right([t for t, _ in history], target) - 1
            if index < 0:
                continue
            symbol_index = result.config.symbols.index(fill["symbol"])
            tick = (
                result.config.tick_values
                or (result.config.tick_cents,) * len(result.config.symbols)
            )[symbol_index]
            markout = fill["side"] * (history[index][1] - fill["price"]) * tick
            values.append(markout)
            features = fill.get("features")
            imbalance = 0 if features is None else features[0]
            key = (
                "low_imbalance"
                if imbalance < -0.3
                else "high_imbalance"
                if imbalance > 0.3
                else "middle"
            )
            groups[key].append(markout)
        output[str(horizon)] = {
            "per_unit_cents": sequence_statistics(values),
            "conditioned_on_delivered_imbalance": {
                key: sequence_statistics(group) for key, group in groups.items()
            },
        }
    return output


def diagnose(result: Result) -> dict[str, Any]:
    books = [row["book"] for row in result.audit if "book" in row]
    two_sided = [book for book in books if book["bids"] and book["asks"]]
    spreads = [float(b["asks"][0][0] - b["bids"][0][0]) for b in two_sided]
    depth = [float(sum(q for _, q in b["bids"] + b["asks"])) for b in two_sided]
    imbalance = [
        (b["bids"][0][1] - b["asks"][0][1]) / (b["bids"][0][1] + b["asks"][0][1]) for b in two_sided
    ]
    times = [row["time"] for row in result.market_events if row["kind"] in {"new", "cancel"}]
    last_mid: dict[str, float] = {}
    returns = []
    for book in two_sided:
        mid = float((book["bids"][0][0] + book["asks"][0][0]) / 2)
        symbol = book["symbol"]
        if symbol in last_mid:
            returns.append(mid - last_mid[symbol])
        last_mid[symbol] = mid
    signs = [float(f["side"]) for f in result.market_events if f["kind"] == "trade"]
    summary = {
        name: sequence_statistics(values)
        for name, values in [
            ("spread", spreads),
            ("depth", depth),
            ("imbalance", imbalance),
            ("message_gap_ns", np.diff(times).astype(float).tolist()),
            ("return", returns),
            ("absolute_return", np.abs(returns).tolist()),
            ("fill_sign", signs),
        ]
    }
    summary["fill_markouts"] = fill_markouts(result)
    return summary


def row(result: Result) -> dict[str, Any]:
    return {"config": asdict(result.config), "metrics": result.metrics, "models": result.models}


def compare(
    configs: dict[str, Config],
    seeds: tuple[int, ...],
    *,
    runner: Callable[[Config], Simulation] = Simulation,
) -> dict[str, Any]:
    if len(seeds) < 2 or len(set(seeds)) != len(seeds) or not configs:
        raise ValueError("Comparisons need distinct paired seeds and named configurations.")
    rows = {
        name: [row(runner(replace(config, seed=seed)).run()) for seed in seeds]
        for name, config in configs.items()
    }
    return summarize_comparison(rows, seeds)


def summarize_comparison(
    rows: dict[str, list[dict[str, Any]]],
    seeds: tuple[int, ...],
) -> dict[str, Any]:
    reference = next(iter(rows))
    effects = {}
    for name in rows:
        a, b = (
            [r["metrics"]["net_pnl_cents"] for r in rows[name]],
            [r["metrics"]["net_pnl_cents"] for r in rows[reference]],
        )
        mean, low, high = paired_interval(a, b)
        effects[name] = {
            "mean_difference_cents": mean,
            "paired_95_interval": [low, high],
            "mean_net_cents": float(np.mean(a)),
            "loss_es_975_cents": expected_shortfall(-np.asarray(a)),
            "mean_filled_units": float(np.mean([r["metrics"]["filled_units"] for r in rows[name]])),
        }
    return {"reference": reference, "seeds": seeds, "rows": rows, "comparisons": effects}


def intervention_study(config: Config, seeds: tuple[int, ...]) -> dict[str, Any]:
    """Visible response versus blind mechanical depletion on paired exogenous paths."""
    records = []
    step = max(10, config.steps // 4)
    for seed in seeds:
        control = Simulation(replace(config, seed=seed, policy="none", liquidate=False))
        control_result = control.run()
        control_path = {
            t: value for t, symbol, value in control.mark_history if symbol == config.symbols[0]
        }
        for visible in [False, True]:
            for sign in [-1, 1]:
                candidate = Simulation(
                    replace(
                        config,
                        seed=seed,
                        policy="none",
                        liquidate=False,
                        impact_visible=visible,
                        interventions=((step, 0, sign, 3),),
                    )
                )
                result = candidate.run()
                path = [
                    (t, sign * (value - control_path[t]))
                    for t, symbol, value in candidate.mark_history
                    if symbol == config.symbols[0] and t in control_path
                ]
                times = [t for t, _ in path]
                # Whole signed paths are retained; no positive-only impact selection.
                records.append(
                    {
                        "seed": seed,
                        "visible": visible,
                        "sign": sign,
                        "row": row(result),
                        "time_ns": times,
                        "signed_response_ticks": [v for _, v in path],
                        "control_metrics": control_result.metrics,
                    }
                )
    return {"rows": records, "purpose": "specified-kernel response, not emergent empirical impact"}


def exposure_attribution(result_row: dict[str, Any]) -> dict[str, float]:
    m = result_row["metrics"]
    return {
        "price_revaluation_cents": float(m["holding_pnl_cents"]),
        "liquidity_execution_cents": float(m["execution_edge_cents"]),
        "costs_cents": float(m["fees_cents"] + m["financing_cost_cents"] + m["impact_cost_cents"]),
        "inventory_time": float(m["inventory_unit_seconds"]),
        "net_cents": float(m["net_pnl_cents"]),
    }


def run_frontier(
    steps: int = 500,
    episodes: int = 20,
    seed_start: int = 920000,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    if not 100 <= steps <= 5000 or not 2 <= episodes <= 256:
        raise ValueError("Frontier studies need 100-5000 steps and 2-256 episodes.")
    emit = progress or (lambda _: None)
    provenance = source_metadata()
    seeds = tuple(range(seed_start, seed_start + episodes))
    train = tuple(range(910000, 910004))
    if set(seeds) & set(train):
        raise ValueError("Frontier training and evaluation overlap.")
    base = replace(baseline_config(steps), unwind_steps=100)
    studies: dict[str, Any] = {}

    emit("F01 distribution and intervention controls")
    generators = {}
    reference_spreads: list[float] = []
    for style in ["nominal", "queue_reactive", "self_exciting"]:
        results = [
            Simulation(replace(base, seed=seed, generator_style=style)).run() for seed in seeds
        ]
        spread = [
            float(b["book"]["asks"][0][0] - b["book"]["bids"][0][0])
            for r in results
            for b in r.audit
            if "book" in b and b["book"]["bids"] and b["book"]["asks"]
        ]
        if style == "nominal":
            reference_spreads = spread
        generators[style] = {
            "rows": [row(r) for r in results],
            "spread_sample": spread,
            "diagnostics": [diagnose(r) for r in results],
            "spread_distance_from_nominal": compare_distributions(reference_spreads, spread),
        }
    studies["f01"] = {
        "generators": generators,
        "intervention": intervention_study(
            replace(base, impact_permanent=0.1, impact_transient=0.7, impact_decay=20), seeds
        ),
    }

    emit("F02 continued-market liquidation")
    exit_config = replace(base, policy="none", initial_inventory=(8,), background_size=1)
    studies["f02"] = compare(
        {"terminal_book": replace(exit_config, unwind_steps=0), "continued_market": exit_config},
        seeds,
    )

    emit("F03 unconditional direction and target inventory")
    studies["f03"] = compare(
        {
            "neutral": base,
            "forecast_quotes": replace(base, signal_mode="forecast"),
            "target_inventory": replace(base, signal_mode="target", target_inventory=3),
        },
        seeds,
    )
    studies["f03"]["attribution"] = {
        name: [exposure_attribution(r) for r in rows]
        for name, rows in studies["f03"]["rows"].items()
    }
    maker_train = [
        Simulation(replace(base, seed=seed, signal_mode="target", target_inventory=3)).run().metrics
        for seed in train
    ]
    target_signed = float(np.mean([m["signed_inventory_unit_seconds"] for m in maker_train]))
    exposure_scores = {}
    for target in range(-2, 5):
        metrics = [
            Simulation(replace(base, seed=seed, directional_only=True, target_inventory=target))
            .run()
            .metrics
            for seed in train
        ]
        exposure_scores[str(target)] = abs(
            float(np.mean([m["signed_inventory_unit_seconds"] for m in metrics])) - target_signed
        )
    selected_target = int(min(exposure_scores, key=lambda x: exposure_scores[x]))
    studies["f03"]["directional_reference"] = [
        row(
            Simulation(
                replace(base, seed=seed, directional_only=True, target_inventory=selected_target)
            ).run()
        )
        for seed in seeds
    ]
    maker_exposure = float(
        np.mean(
            [
                r["metrics"]["signed_inventory_unit_seconds"]
                for r in studies["f03"]["rows"]["target_inventory"]
            ]
        )
    )
    reference_exposure = float(
        np.mean(
            [
                r["metrics"]["signed_inventory_unit_seconds"]
                for r in studies["f03"]["directional_reference"]
            ]
        )
    )
    studies["f03"]["exposure_match"] = {
        "selection_seeds": train,
        "training_exposure_scores": exposure_scores,
        "selected_target": selected_target,
        "maker_signed_unit_seconds": maker_exposure,
        "reference_signed_unit_seconds": reference_exposure,
        "matched_within_10pct": abs(maker_exposure - reference_exposure)
        <= 0.1 * max(abs(maker_exposure), 0.01),
        "interpretation": (
            "Training-selected causal aggressive exposure control; "
            "unmatched evaluation remains explicit."
        ),
    }

    emit("F04 precision and inference layout")
    calibration = calibrate(train, max(300, steps))
    studies["f04"] = run_numerics(calibration.forecasts, min(300, steps), (960000, 960001, 960002))

    emit("F05 financing, capital and obligations")
    studies["f05"] = compare(
        {
            "zero_cost": replace(base, quoting_obligation=0.8),
            "funded": replace(
                base,
                quoting_obligation=0.8,
                funding_rate=0.05,
                borrow_rate=0.03,
                capital_rate=0.1,
                operating_cost_per_second=100,
            ),
            "withdrawn": replace(base, policy="none", quoting_obligation=0.8),
        },
        seeds,
    )

    funded = replace(
        base,
        borrow_rate=0.03,
        funding_rate=0.05,
        capital_rate=0.1,
        operating_cost_per_second=100,
        quoting_obligation=0.6,
    )
    frontier_rows = compare(
        {
            f"spread{distance}_size{size}": replace(
                funded, quote_distance=distance, order_size=size
            )
            for distance in [1, 2, 3]
            for size in [1, 2]
        },
        seeds,
    )
    names = list(frontier_rows["rows"])
    points = []
    for name in names:
        metrics = [r["metrics"] for r in frontier_rows["rows"][name]]
        points.append(
            (
                float(np.mean([m["economic_pnl_cents"] for m in metrics])),
                -expected_shortfall([-m["net_pnl_cents"] for m in metrics]),
                float(np.mean([m["two_sided_service_fraction"] for m in metrics])),
                -float(np.mean([m["capital_cent_seconds"] for m in metrics])),
            )
        )
    studies["f05"]["descriptive_frontier"] = {
        "evaluation": frontier_rows,
        "objectives": [
            "economic_profit",
            "negative_ES",
            "two_sided_service",
            "negative_capital_time",
        ],
        "nondominated": [names[i] for i in pareto_front(points)],
        "selection": "descriptive full grid; no evaluation winner is deployed",
    }
    annual = Config(
        steps=1,
        policy="none",
        market_family="simple",
        initial_inventory=(-2,),
        world_interval_ms=31557600000,
        volatility=0,
        liquidate=False,
        borrow_rate=0.1,
        funding_rate=0.05,
        capital_rate=0.1,
        feed_delay=0,
        order_delay=0,
        cancel_delay=0,
        report_delay=0,
    )
    studies["f05"]["annual_accounting_reference"] = {
        convention: row(Simulation(replace(annual, accounting=convention)).run())
        for convention in ["cash", "futures"]
    }

    emit("F06 noisy competitor and signal disclosure")
    competition = replace(base, competitor_noise_ticks=2)
    studies["f06"] = compare(
        {
            "no_signal_fixed": competition,
            "signal_fixed": replace(competition, signal_mode="forecast"),
            "no_signal_learning": replace(
                competition, competitor_learning=True, quote_disclosure=True
            ),
            "signal_learning": replace(
                competition, signal_mode="forecast", competitor_learning=True, quote_disclosure=True
            ),
        },
        seeds,
    )
    cells = studies["f06"]["rows"]
    disclosure = [
        cells["signal_learning"][i]["metrics"]["net_pnl_cents"]
        - cells["no_signal_learning"][i]["metrics"]["net_pnl_cents"]
        - cells["signal_fixed"][i]["metrics"]["net_pnl_cents"]
        + cells["no_signal_fixed"][i]["metrics"]["net_pnl_cents"]
        for i in range(len(seeds))
    ]
    studies["f06"]["disclosure_difference_in_differences"] = paired_interval(
        disclosure, np.zeros(len(disclosure))
    )

    emit("F07 joint quoting and costly hedge impact")
    hedge = replace(
        base,
        symbols=("A", "B"),
        initial_inventory=(4, 0),
        hedge=True,
        hedge_ratio=0.8,
        quote_secondary=False,
        risk_aversion=0.2,
        impact_permanent=0.05,
        impact_transient=0.5,
    )
    studies["f07"] = compare(
        {
            "mechanical_only": replace(hedge, impact_permanent=0, impact_transient=0),
            "impact_separate": hedge,
            "impact_joint": replace(hedge, joint_hedge_impact=True),
        },
        seeds,
    )

    emit("N01 scheduled announcements")
    news = replace(
        hedge,
        impact_permanent=0,
        impact_transient=0,
        news_steps=(steps // 2,),
        news_window_ms=25,
        quoting_obligation=0.6,
    )
    studies["n01"] = compare(
        {name: replace(news, news_policy=name) for name in ["none", "widen", "reduce", "hedge"]},
        seeds,
    )

    emit("F08 multi-contract options and Greek controls")
    example = options_example(steps=max(30, steps // 5))
    contracts = tuple(example.contracts.values())
    option_seeds = tuple(seed + 20000 for seed in seeds)
    option_rows = {}
    # A frozen synthetic inventory challenge is visible in the order log, not a free position.
    option_base = replace(example.config, interventions=((5, 1, -1, 1), (8, 2, -1, 1)))
    selections = {}
    training_rows = {}
    for aversion in [0.03, 0.3, 1.0]:
        key = str(aversion)
        training_rows[key] = [
            row(
                OptionsSimulation(
                    replace(option_base, seed=seed, risk_aversion=aversion),
                    contracts,
                    OptionsSettings(hedge_policy="joint"),
                ).run()
            )
            for seed in train
        ]
        loss = [-r["metrics"]["net_pnl_cents"] for r in training_rows[key]]
        selections[key] = float(np.mean(loss)) + 0.5 * expected_shortfall(loss, 0.9)
    selected = float(min(selections, key=lambda key: selections[key]))
    for policy in ["none", "delta", "joint"]:
        option_rows[policy] = [
            row(
                OptionsSimulation(
                    replace(option_base, seed=seed, risk_aversion=selected),
                    contracts,
                    OptionsSettings(hedge_policy=policy),
                ).run()
            )
            for seed in option_seeds
        ]
    studies["f08"] = {
        "training_seeds": train,
        "training_rows": training_rows,
        "selection_scores": selections,
        "selected_risk_aversion": selected,
        "test_seeds": option_seeds,
        "rows": option_rows,
        "selection": "training-only mean-loss + 0.5 empirical ES90; not deep RL",
    }

    emit("F09 structural generator transfer and objective-matched learning")
    transfer = {}
    development = {}
    for style in ["nominal", "queue_reactive", "self_exciting"]:
        scores = {}
        for distance in [1.0, 2.0, 3.0]:
            scores[str(distance)] = float(
                np.mean(
                    [
                        Simulation(
                            replace(base, seed=seed, generator_style=style, quote_distance=distance)
                        )
                        .run()
                        .metrics["net_pnl_cents"]
                        for seed in train
                    ]
                )
            )
        development[style] = scores
        selected_distance = float(max(scores, key=lambda key: scores[key]))
        transfer[style] = {
            target: [
                row(
                    Simulation(
                        replace(
                            base,
                            seed=seed,
                            generator_style=target,
                            quote_distance=selected_distance,
                        )
                    ).run()
                )
                for seed in seeds
            ]
            for target in ["nominal", "queue_reactive", "self_exciting"]
        }
    studies["f09"] = {
        "training_seeds": train,
        "selection_scores": development,
        "transfer": transfer,
        "controlled_q_learning": learn_quote_mdp(QuoteMDP()),
    }
    if source_metadata()["package_source_sha256"] != provenance["package_source_sha256"]:
        raise ValueError("Source changed during the frontier programme.")
    return {
        "version": provenance["version"],
        "provenance": provenance,
        "test_seeds": seeds,
        "training_seeds": train,
        "studies": studies,
        "limitations": "Synthetic mechanism tests; no empirical calibration or paper replication.",
    }
