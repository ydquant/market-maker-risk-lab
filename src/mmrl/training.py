"""Probe-policy calibration from complete synthetic episodes, with censored labels."""

from bisect import bisect_right
from dataclasses import dataclass, replace
from typing import Any

import numpy as np
from numpy.typing import NDArray

from mmrl.economics import baseline_config
from mmrl.forecasting import FittedModel, Forecasts, fit_model
from mmrl.research_models import ExitRiskModel, RecoveryModel, fit_recovery
from mmrl.simulation import STEP_NS, Config, Result, Simulation


@dataclass(frozen=True)
class Calibration:
    forecasts: Forecasts
    order_examples: int
    filled_examples: int
    seeds: tuple[int, ...]
    family: str
    horizon_steps: int
    covariance: NDArray[np.float64]
    exit_model: ExitRiskModel | None = None
    recovery_model: RecoveryModel | None = None
    auxiliary_counts: dict[str, int] | None = None
    training_config: Config | None = None


def label_probes(sim: Simulation, result: Result, horizon: int) -> list[dict[str, Any]]:
    history = {
        s: [(t, m) for t, symbol, m in sim.mark_history if symbol == s] for s in sim.config.symbols
    }
    rows = []
    stop = (sim.config.steps - 1) * STEP_NS
    reporting = sim.now  # Frozen session fitting waits until all reports have drained.
    for order in result.orders:
        if order["action"] != "new" or order["aggressive"] or order["features"] is None:
            continue
        start = order["time"]
        deadline = start + horizon * STEP_NS
        if deadline > stop:
            continue
        fills = [
            f
            for f in result.fills
            if f["order_id"] == order["order_id"] and f["timestamp"] <= deadline
        ]
        markout, markout_end = None, reporting
        if fills:
            fill = fills[0]
            target = fill["timestamp"] + horizon * STEP_NS
            if target <= stop:
                series = history[order["symbol"]]
                index = bisect_right([t for t, _ in series], target) - 1
                # Quote edge and this target share the decision-time reference.
                markout = fill["side"] * (series[index][1] - order["observed_mid"])
                markout_end = reporting
        rows.append(
            {
                "features": order["features"],
                "filled": int(bool(fills)),
                "start": start,
                "end": reporting,
                "markout": markout,
                "markout_end": markout_end,
            }
        )
    return rows


def validate_forecasts(
    calibration: Calibration, seeds: tuple[int, ...], steps: int = 500
) -> dict[str, Any]:
    if set(seeds) & set(calibration.seeds) or not seeds:
        raise ValueError("Forecast validation episodes must be separate from training.")
    probabilities, targets, errors = [], [], []
    latency_errors: list[float] = []
    hedge_errors: list[float] = []
    for seed in seeds:
        sim = Simulation(probe_config(seed, steps, "jump", calibration.training_config))
        result = sim.run()
        for order in result.orders:
            if order["action"] != "new" or order["features"] is None:
                continue
            reports = [
                r["time"]
                for r in result.audit
                if r["kind"] == "report" and r.get("order_id") == order["order_id"]
            ]
            if reports and calibration.forecasts.latency is not None:
                target = (min(reports) - order["time"]) / 1e6
                predicted = np.expm1(
                    np.clip(calibration.forecasts.latency.predict(order["features"])[0], 0, 20)
                )
                latency_errors.append(abs(float(predicted) - target))
            fills = [f for f in result.fills if f["order_id"] == order["order_id"]]
            if order["purpose"] == "hedge" and fills and calibration.forecasts.hedge is not None:
                quantity = sum(f["quantity"] for f in fills)
                price = sum(f["price"] * f["quantity"] for f in fills) / quantity
                target = order["side"] * (price - order["observed_mid"]) + sim.fee_rate(
                    order["symbol"], False
                ) / sim.tick_value(order["symbol"])
                hedge_errors.append(
                    abs(float(calibration.forecasts.hedge.predict(order["features"])[0]) - target)
                )
        for row in label_probes(sim, result, calibration.horizon_steps):
            probabilities.append(float(calibration.forecasts.fill.predict(row["features"])[0]))
            targets.append(row["filled"])
            if row["markout"] is not None:
                errors.append(
                    abs(
                        float(calibration.forecasts.markout.predict(row["features"])[0])
                        - row["markout"]
                    )
                )
    if not probabilities:
        raise ValueError("No complete forecast validation labels.")
    p, y = np.asarray(probabilities), np.asarray(targets)
    bins = []
    bin_index = np.minimum(9, np.floor(p * 10).astype(int))
    for left in range(10):
        mask = bin_index == left
        if mask.any():
            bins.append(
                {
                    "predicted": float(p[mask].mean()),
                    "observed": float(y[mask].mean()),
                    "count": int(mask.sum()),
                }
            )
    return {
        "seeds": list(seeds),
        "family": "jump",
        "orders": len(y),
        "fills": len(errors),
        "brier": float(np.mean((p - y) ** 2)),
        "latency_mae_ms": float(np.mean(latency_errors)) if latency_errors else None,
        "hedge_cost_mae_ticks": float(np.mean(hedge_errors)) if hedge_errors else None,
        "latency_examples": len(latency_errors),
        "hedge_examples": len(hedge_errors),
        "markout_mae_ticks": float(np.mean(errors)) if errors else None,
        "reliability": bins,
        "fitted_on_validation": False,
    }


def probe_config(seed: int, steps: int, family: str, template: Config | None = None) -> Config:
    base = template or baseline_config(steps)
    if base.world_interval_ms != 1:
        raise ValueError("Execution-head calibration requires millisecond world events.")
    ticks = (
        tuple(base.tick_values[min(i, len(base.tick_values) - 1)] for i in [0, 1, 1])
        if base.tick_values
        else ()
    )
    fees = (
        tuple(base.fee_values[min(i, len(base.fee_values) - 1)] for i in [0, 1, 1])
        if base.fee_values
        else ()
    )
    return replace(
        base,
        tick_values=ticks,
        fee_values=fees,
        background_sizes=(
            tuple(base.background_sizes[min(i, len(base.background_sizes) - 1)] for i in [0, 1, 1])
            if base.background_sizes
            else ()
        ),
        joint_hedge_impact=False,
        news_steps=tuple(t for t in base.news_steps if t < steps),
        interventions=(),
        kill_at_step=None,
        directional_only=False,
        signal_mode="none",
        steps=steps,
        initial_inventory=(),
        hedge=False,
        capacity_policy="none",
        seed=seed,
        policy="probe",
        order_size=1,
        quote_interval=5,
        market_family=family,
        symbols=("A", "B", "H"),
        hedge_probes=True,
    )


def fit_rows(
    rows: list[dict[str, Any]], cutoff: int, logistic: bool = False
) -> tuple[FittedModel, tuple[FittedModel, ...]]:
    x = np.asarray([r["features"] for r in rows])
    y = np.asarray([r["target"] for r in rows])
    starts = np.asarray([r["start"] for r in rows])
    ends = np.asarray([r["end"] for r in rows])
    groups = np.asarray([r["session"] for r in rows])
    model = fit_model(x, y, starts, ends, cutoff, logistic=logistic)
    rng = np.random.default_rng(42)
    ensemble = []
    for _ in range(3):
        blocks = rng.choice(np.unique(groups), len(np.unique(groups)), replace=True)
        idx = np.concatenate([np.flatnonzero(groups == g) for g in blocks])
        ensemble.append(
            fit_model(x[idx], y[idx], starts[idx], ends[idx], cutoff, logistic=logistic)
        )
    return model, tuple(ensemble)


def exit_label(sim: Simulation, result: Result, symbol: str) -> dict[str, Any]:
    state = sim.exit_samples[symbol]
    q = sim.ledger.positions.get(symbol, 0)
    final_mark = float(sim.marks().get(symbol, 0))
    executions = [
        f for f in result.fills if f["symbol"] == symbol and f["timestamp"] >= state["time"]
    ]
    cash = sum(
        -f["side"] * f["quantity"] * f["price"] - f["fee_cents"] / sim.config.tick_cents
        for f in executions
    )
    loss = state["actual_position"] * state["mark"] - cash - q * final_mark
    # The exit experiment uses the declared bounded positive-price universe.
    maximum = (abs(state["actual_position"]) + state["features"][-1]) * 1_100_000 + 100
    last = max([f["timestamp"] for f in executions] + [state["time"]])
    duration = (last - state["time"]) / 1e9 if q == 0 else 0.1
    done = q == 0 and duration <= 0.1
    return {
        "features": state["features"],
        "duration": min(duration, 0.1),
        "completed": done,
        "loss": loss if done else max(loss, maximum),
    }


def calibrate(
    seeds: tuple[int, ...] = tuple(range(8)),
    steps: int = 500,
    family: str = "clustered",
    horizon: int = 20,
    template: Config | None = None,
) -> Calibration:
    if len(seeds) < 2 or len(set(seeds)) != len(seeds) or steps <= 2 * horizon or horizon < 1:
        raise ValueError("Use distinct training seeds and complete label horizons.")
    rows: dict[str, list[dict[str, Any]]] = {k: [] for k in ["fill", "markout", "latency", "hedge"]}
    recovery_rows: list[dict[str, Any]] = []
    exit_rows = []
    changes = []
    covariance_horizon = min(100, max(horizon, steps // 3))
    stride = (steps + 1000) * STEP_NS
    for session, seed in enumerate(seeds):
        sim = Simulation(
            replace(probe_config(seed, steps, family, template), stress=session % 2 == 1)
        )
        result = sim.run()
        for row in label_probes(sim, result, horizon):
            common = {
                "features": row["features"],
                "start": session * stride + row["start"],
                "end": session * stride + sim.now,
                "session": session,
            }
            rows["fill"].append({**common, "target": row["filled"]})
            if row["markout"] is not None:
                rows["markout"].append({**common, "target": row["markout"]})
        for order in result.orders:
            if order["action"] != "new" or order["features"] is None:
                continue
            reports = [
                r["time"]
                for r in result.audit
                if r["kind"] == "report" and r.get("order_id") == order["order_id"]
            ]
            common = {
                "features": order["features"],
                "start": session * stride + order["time"],
                "end": session * stride + sim.now,
                "session": session,
            }
            if reports:
                rows["latency"].append(
                    {**common, "target": np.log1p((min(reports) - order["time"]) / 1e6)}
                )
            fills = [f for f in result.fills if f["order_id"] == order["order_id"]]
            if order["purpose"] == "hedge" and fills:
                quantity = sum(f["quantity"] for f in fills)
                price = sum(f["price"] * f["quantity"] for f in fills) / quantity
                cost = order["side"] * (price - order["observed_mid"]) + sim.fee_rate(
                    order["symbol"], False
                ) / sim.tick_value(order["symbol"])
                rows["hedge"].append({**common, "target": cost})
        history = {
            symbol: [m for _, s, m in sim.mark_history if s == symbol] for symbol in ("A", "B")
        }
        # Non-overlapping horizon returns reduce asynchronous one-step covariance bias.
        values = np.asarray([history[s] for s in ("A", "B")])[:, ::covariance_horizon]
        values *= np.array([sim.tick_value(s) for s in ("A", "B")])[:, None]
        changes.extend(np.diff(values, axis=1).T.tolist())
        for symbol in ("A", "B"):
            recovery_rows.extend(sim.recovery[symbol].rows)
            exit_rows.append(exit_label(sim, result, symbol))
        # Additional carried positions identify exit capacity without future inputs.
        cfg = replace(
            probe_config(seed + 100000, 120, family, template),
            policy="none",
            hedge_probes=False,
            symbols=("A",),
            background_sizes=(),
            tick_values=()
            if template is None or not template.tick_values
            else (template.tick_values[0],),
            fee_values=()
            if template is None or not template.fee_values
            else (template.fee_values[0],),
            background_size=2 if session % 2 else 12,
            market_family="thin" if session % 2 else family,
        )
        quantity = 1 + session % min(12, cfg.inventory_limit)
        position = quantity if session % 2 else -quantity
        carry = Simulation(replace(cfg, initial_inventory=(position,)))
        closed = carry.run()
        exit_rows.append(exit_label(carry, closed, "A"))
    cutoff = len(seeds) * stride
    fitted = {name: fit_rows(records, cutoff, name == "fill") for name, records in rows.items()}
    forecasts = Forecasts(
        fitted["fill"][0],
        fitted["markout"][0],
        fitted["markout"][1],
        fitted["fill"][1],
        horizon / 1000,
        fitted["latency"][0],
        fitted["latency"][1],
        fitted["hedge"][0],
        fitted["hedge"][1],
    )
    exit_model = ExitRiskModel().fit(
        [r["features"] for r in exit_rows],
        [r["duration"] for r in exit_rows],
        [r["completed"] for r in exit_rows],
        [r["loss"] for r in exit_rows],
    )
    recovery_model = None
    if len(recovery_rows) >= 3 and any(r["event"] for r in recovery_rows):
        recovery_model = fit_recovery(
            [r["features"] for r in recovery_rows],
            [r["duration"] for r in recovery_rows],
            [r["event"] for r in recovery_rows],
        )
    covariance = np.asarray(np.cov(np.asarray(changes).T), float) * (1000 / covariance_horizon)
    covariance += np.eye(2) * max(float(np.trace(covariance)), 1) * 1e-6
    return Calibration(
        forecasts,
        len(rows["fill"]),
        len(rows["markout"]),
        seeds,
        family,
        horizon,
        covariance,
        exit_model,
        recovery_model,
        {
            **{k: len(v) for k, v in rows.items()},
            "exit": len(exit_rows),
            "covariance_horizon_ms": covariance_horizon,
            "recovery_intervals": len(recovery_rows),
            "recoveries": sum(r["event"] for r in recovery_rows),
        },
        probe_config(seeds[0], steps, family, template),
    )
