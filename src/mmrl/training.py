"""Probe-policy calibration from complete synthetic episodes, with censored labels."""

from bisect import bisect_right
from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray

from mmrl.forecasting import Forecasts, fit_model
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


def label_probes(sim: Simulation, result: Result, horizon: int) -> list[dict[str, Any]]:
    history = {
        s: [(t, m) for t, symbol, m in sim.mark_history if symbol == s] for s in sim.config.symbols
    }
    rows = []
    stop = (sim.config.steps - 1) * STEP_NS
    reporting = int(round(max(sim.config.feed_delay, sim.config.report_delay) * STEP_NS))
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
        markout, markout_end = None, deadline + reporting
        if fills:
            fill = fills[0]
            target = fill["timestamp"] + horizon * STEP_NS
            if target <= stop:
                series = history[order["symbol"]]
                index = bisect_right([t for t, _ in series], target) - 1
                markout = fill["side"] * (series[index][1] - fill["pre_mid"])
                markout_end = target + reporting
        rows.append(
            {
                "features": order["features"],
                "filled": int(bool(fills)),
                "start": start,
                "end": deadline + reporting,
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
    for seed in seeds:
        sim = Simulation(
            Config(
                seed=seed,
                steps=steps,
                policy="probe",
                order_size=1,
                quote_interval=5,
                market_family="jump",
                symbols=("A", "B"),
            )
        )
        result = sim.run()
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
    for left in np.arange(0, 1, 0.1):
        mask = (p >= left) & (p < left + 0.1)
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
        "markout_mae_ticks": float(np.mean(errors)) if errors else None,
        "reliability": bins,
        "fitted_on_validation": False,
    }


def calibrate(
    seeds: tuple[int, ...] = tuple(range(8)),
    steps: int = 500,
    family: str = "clustered",
    horizon: int = 20,
) -> Calibration:
    if len(seeds) < 2 or len(set(seeds)) != len(seeds) or steps <= 2 * horizon or horizon < 1:
        raise ValueError("Use distinct training seeds and complete label horizons.")
    examples, targets, times, ends, groups = [], [], [], [], []
    filled_x, markouts, filled_times, filled_ends, filled_groups = [], [], [], [], []
    changes = []
    stride = (steps + 1000) * STEP_NS
    for session, seed in enumerate(seeds):
        sim = Simulation(
            Config(
                seed=seed,
                steps=steps,
                policy="probe",
                order_size=1,
                quote_interval=5,
                market_family=family,
                symbols=("A", "B"),
            )
        )
        result = sim.run()
        history = {
            s: [(t, m) for t, symbol, m in sim.mark_history if symbol == s]
            for s in sim.config.symbols
        }
        aligned = [[m for _, m in history[s]] for s in sim.config.symbols]
        changes.extend(np.diff(np.asarray(aligned), axis=1).T.tolist())
        for row in label_probes(sim, result, horizon):
            examples.append(row["features"])
            targets.append(row["filled"])
            times.append(session * stride + row["start"])
            ends.append(session * stride + row["end"])
            groups.append(session)
            if row["markout"] is not None:
                filled_x.append(row["features"])
                markouts.append(row["markout"])
                filled_times.append(session * stride + row["start"])
                filled_ends.append(session * stride + row["markout_end"])
                filled_groups.append(session)
    if len(filled_x) < 3:
        raise ValueError("Not enough completed fills to fit a conditional markout model.")
    cutoff = len(seeds) * stride
    fill_model = fit_model(examples, targets, times, ends, cutoff, logistic=True)
    markout_model = fit_model(filled_x, markouts, filled_times, filled_ends, cutoff)
    rng = np.random.default_rng(42)
    ensemble = []
    fill_ensemble = []
    group_array = np.asarray(filled_groups)
    for _ in range(3):
        blocks = rng.choice(np.unique(group_array), size=len(np.unique(group_array)), replace=True)
        indices = np.concatenate([np.flatnonzero(group_array == block) for block in blocks])
        ensemble.append(
            fit_model(
                np.asarray(filled_x)[indices],
                np.asarray(markouts)[indices],
                np.asarray(filled_times)[indices],
                np.asarray(filled_ends)[indices],
                cutoff,
            )
        )
        order_groups = np.asarray(groups)
        order_blocks = rng.choice(
            np.unique(order_groups), size=len(np.unique(order_groups)), replace=True
        )
        order_indices = np.concatenate(
            [np.flatnonzero(order_groups == block) for block in order_blocks]
        )
        fill_ensemble.append(
            fit_model(
                np.asarray(examples)[order_indices],
                np.asarray(targets)[order_indices],
                np.asarray(times)[order_indices],
                np.asarray(ends)[order_indices],
                cutoff,
                logistic=True,
            )
        )
    covariance = np.asarray(np.cov(np.asarray(changes).T), float) * 1000
    return Calibration(
        Forecasts(fill_model, markout_model, tuple(ensemble), tuple(fill_ensemble), horizon / 1000),
        len(examples),
        len(filled_x),
        seeds,
        family,
        horizon,
        covariance,
    )
