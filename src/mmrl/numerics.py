"""Measure decision sensitivity with frozen models, including actual float32 heads."""

import hashlib
import json
from dataclasses import asdict
from typing import Any, cast

import numpy as np
from numpy.typing import ArrayLike, NDArray

from mmrl.control import OptimalQuoter
from mmrl.forecasting import Forecasts
from mmrl.simulation import Config, Simulation


class InferenceLayout:
    def __init__(self, models: Forecasts, mode: str) -> None:
        if mode not in {"batch", "batch_repeat", "scalar", "reversed", "float32"}:
            raise ValueError("Unknown inference layout.")
        self.models = models
        self.mode = mode
        if mode == "float32":

            def precision(value: Any) -> Any:
                if isinstance(value, dict):
                    return {
                        k: ("float32" if k == "precision" else precision(v))
                        for k, v in value.items()
                    }
                if isinstance(value, list):
                    return [precision(v) for v in value]
                return value

            self.models = Forecasts.restore(precision(models.record()))

    def __getattr__(self, name: str) -> Any:
        return getattr(self.models, name)

    def evaluate(self, features: ArrayLike, method: str) -> NDArray[np.float64]:
        x = np.atleast_2d(np.asarray(features, float))
        operation = getattr(self.models, method)
        if self.mode == "scalar":
            return np.asarray(np.vstack([operation(row)[0] for row in x]), dtype=float)
        if self.mode == "reversed":
            return np.asarray(operation(x[::-1])[::-1], dtype=float)
        return np.asarray(operation(x), dtype=float)

    def predict_actions(self, features: ArrayLike) -> NDArray[np.float64]:
        return self.evaluate(features, "predict_actions")

    def auxiliary_errors(self, features: ArrayLike) -> NDArray[np.float64]:
        return self.evaluate(features, "auxiliary_errors")


class DecisionTrace(Simulation):
    def __init__(self, config: Config, quoter: OptimalQuoter) -> None:
        super().__init__(config, quoter)
        self.decisions: dict[tuple[int, str], tuple[Any, ...]] = {}
        self.margins: list[float] = []

    def desired(self, symbol: str) -> tuple[int, int, int, int] | None:
        choice = super().desired(symbol)
        bid, ask, buy, sell = (0, 0, 0, 0) if choice is None else choice
        self.decisions[(self.now, symbol)] = (
            bid if buy else None,
            ask if sell else None,
            buy,
            sell,
        )
        if choice is not None and np.isfinite(self.quoter.last_margin):
            self.margins.append(self.quoter.last_margin)
        return choice


def compare_decisions(baseline: dict[Any, Any], candidate: dict[Any, Any]) -> dict[str, Any]:
    keys = sorted(set(baseline) | set(candidate))
    changes = [
        {
            "time": t,
            "symbol": s,
            "baseline": baseline.get((t, s)),
            "candidate": candidate.get((t, s)),
        }
        for t, s in keys
        if baseline.get((t, s)) != candidate.get((t, s))
    ]
    return {
        "decisions": len(keys),
        "changed": len(changes),
        "flip_rate": len(changes) / max(1, len(keys)),
        "differences": changes,
    }


def run_numerics(forecasts: Forecasts, steps: int, seeds: tuple[int, ...]) -> dict[str, Any]:
    if steps < 20 or not seeds or len(set(seeds)) != len(seeds):
        raise ValueError("Numerical diagnostics need positive, distinct episodes.")
    rows = []
    for seed in seeds:
        config = Config(
            seed=seed,
            steps=steps,
            policy="robust_optimal",
            symbols=("A", "B"),
            hedge=True,
            hedge_ratio=0.8,
            quote_secondary=False,
            order_size=2,
        )
        reference: DecisionTrace | None = None
        reference_metrics = None
        for mode in ["batch", "batch_repeat", "scalar", "reversed", "float32"]:
            quoter = OptimalQuoter(
                cast(Forecasts, InferenceLayout(forecasts, mode)),
                typed_uncertainty=True,
                uncertainty_weight=1,
            )
            sim = DecisionTrace(config, quoter)
            result = sim.run()
            if reference is None:
                reference, reference_metrics = sim, result.metrics
            comparison = compare_decisions(reference.decisions, sim.decisions)
            if mode == "batch_repeat" and (
                comparison["changed"] or result.metrics != reference_metrics
            ):
                raise AssertionError("An identical rerun did not reproduce.")
            rows.append(
                {
                    "seed": seed,
                    "mode": mode,
                    "config": asdict(config),
                    **comparison,
                    "minimum_action_margin": min(sim.margins, default=0.0),
                    "near_ties_1e_7": sum(margin < 1e-7 for margin in sim.margins),
                    "fill_path_equal": reference.fill_log == sim.fill_log,
                    "order_path_equal": reference.order_log == sim.order_log,
                    "quote_path": [
                        (t, symbol, choice) for (t, symbol), choice in sim.decisions.items()
                    ],
                    "fill_path_sha256": hashlib.sha256(
                        json.dumps(sim.fill_log, sort_keys=True).encode()
                    ).hexdigest(),
                    "order_path_sha256": hashlib.sha256(
                        json.dumps(sim.order_log, sort_keys=True).encode()
                    ).hexdigest(),
                    "baseline_metrics": reference_metrics,
                    "metrics": result.metrics,
                }
            )
    return {
        "rows": rows,
        "frozen_models": forecasts.record(),
        "steps": steps,
        "seeds": seeds,
        "denominator": "scheduled quote decisions, including withdrawal",
        "boundary_example": {
            "float64_trade": bool(np.float64(1 + 1e-8) > 1),
            "float32_trade": bool(np.float32(1 + 1e-8) > 1),
            "meaning": "one constructed threshold, not an observed quote flip",
        },
    }
