"""Estimators and finite-state controls for the five registered research questions."""

from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.optimize import minimize
from scipy.special import expit

from mmrl.evaluation import expected_shortfall


@dataclass(frozen=True)
class ExitEstimate:
    failure_upper: float
    loss_es: float
    neighbours: int


class ExitRiskModel:
    """Local empirical survival with conservative treatment of censored exits.

    Loss inputs are declared upper bounds for censored records, not invented fills.
    Wilson intervals cover binomial sampling under its assumptions, not model shift.
    """

    def record(self) -> dict[str, Any]:
        return {
            k: getattr(self, k).tolist()
            for k in ["mean", "scale", "features", "duration", "completed", "losses"]
        }

    @classmethod
    def restore(cls, record: dict[str, Any]) -> "ExitRiskModel":
        model = cls()
        for key in ["mean", "scale", "features", "duration", "losses"]:
            setattr(model, key, np.asarray(record[key], float))
        model.completed = np.asarray(record["completed"], bool)
        if (
            model.features.ndim != 2
            or model.mean.shape != (model.features.shape[1],)
            or model.scale.shape != model.mean.shape
            or np.any(model.scale <= 0)
            or any(
                a.shape != (len(model.features),)
                for a in [model.duration, model.losses, model.completed]
            )
            or not all(
                np.isfinite(a).all()
                for a in [model.mean, model.scale, model.features, model.duration, model.losses]
            )
        ):
            raise ValueError("Invalid exit model record.")
        return model

    def fit(
        self,
        features: ArrayLike,
        durations: ArrayLike,
        completed: ArrayLike,
        loss_bounds: ArrayLike,
    ) -> "ExitRiskModel":
        x, t = np.asarray(features, float), np.asarray(durations, float)
        raw_done = np.asarray(completed, float)
        done, losses = raw_done.astype(bool), np.asarray(loss_bounds, float)
        if (
            x.ndim != 2
            or len(x) < 3
            or any(a.shape != (len(x),) for a in [t, done, losses])
            or not all(np.isfinite(a).all() for a in [x, t, losses])
            or np.any(t < 0)
            or np.any((raw_done != 0) & (raw_done != 1))
        ):
            raise ValueError("Invalid exit-time training records.")
        self.mean, self.scale = x.mean(axis=0), np.maximum(x.std(axis=0), 1e-8)
        self.features, self.duration, self.completed, self.losses = (
            (x - self.mean) / self.scale,
            t,
            done,
            losses,
        )
        return self

    def predict(self, features: ArrayLike, horizon: float, neighbours: int = 30) -> ExitEstimate:
        x = np.asarray(features, float)
        if (
            not np.isfinite(horizon)
            or horizon < 0
            or neighbours < 1
            or x.shape != self.mean.shape
            or not np.isfinite(x).all()
        ):
            raise ValueError("Invalid exit-risk query.")
        distance = np.sum((self.features - (x - self.mean) / self.scale) ** 2, axis=1)
        selected = np.argsort(distance, kind="stable")[:neighbours]
        failure = (~self.completed[selected]) | (self.duration[selected] > horizon)
        n, p, z = len(selected), float(failure.mean()), 1.96
        upper = (p + z * z / (2 * n) + z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / (
            1 + z * z / n
        )
        return ExitEstimate(float(upper), expected_shortfall(self.losses[selected]), n)


@dataclass(frozen=True)
class RecoveryModel:
    mean: NDArray[np.float64]
    scale: NDArray[np.float64]
    coefficients: NDArray[np.float64]

    def record(self) -> dict[str, Any]:
        return {
            "mean": self.mean.tolist(),
            "scale": self.scale.tolist(),
            "coefficients": self.coefficients.tolist(),
        }

    @classmethod
    def restore(cls, record: dict[str, Any]) -> "RecoveryModel":
        mean, scale, beta = (
            np.asarray(record[k], float) for k in ["mean", "scale", "coefficients"]
        )
        if (
            mean.ndim != 1
            or scale.shape != mean.shape
            or beta.shape != (len(mean) + 1,)
            or np.any(scale <= 0)
            or not all(np.isfinite(a).all() for a in [mean, scale, beta])
        ):
            raise ValueError("Invalid recovery model record.")
        return cls(mean, scale, beta)

    def probability(self, features: ArrayLike, horizon: float) -> NDArray[np.float64]:
        x = np.atleast_2d(np.asarray(features, float))
        if (
            not np.isfinite(horizon)
            or horizon < 0
            or x.shape[1] != len(self.mean)
            or not np.isfinite(x).all()
        ):
            raise ValueError("Invalid recovery query.")
        z = self.coefficients[0] + (x - self.mean) / self.scale @ self.coefficients[1:]
        hazard = np.exp(np.clip(z, -30, 30))
        return np.asarray(-np.expm1(-hazard * horizon), float)


def fit_recovery(
    features: ArrayLike, duration: ArrayLike, recovered: ArrayLike, ridge: float = 0.1
) -> RecoveryModel:
    x, t, event = (
        np.asarray(features, float),
        np.asarray(duration, float),
        np.asarray(recovered, float),
    )
    if (
        x.ndim != 2
        or len(x) < 3
        or t.shape != (len(x),)
        or event.shape != t.shape
        or np.any(t <= 0)
        or np.any((event != 0) & (event != 1))
        or ridge <= 0
        or not np.isfinite(ridge)
        or not all(np.isfinite(a).all() for a in [x, t, event])
    ):
        raise ValueError("Invalid censored recovery records.")
    mean, scale = x.mean(axis=0), np.maximum(x.std(axis=0), 1e-8)
    design = np.column_stack([np.ones(len(x)), (x - mean) / scale])

    def objective(beta: NDArray[np.float64]) -> tuple[float, NDArray[np.float64]]:
        raw = design @ beta
        z = np.clip(raw, -30, 30)
        penalty = beta.copy()
        penalty[0] = 0
        loss = np.sum(t * np.exp(z) - event * z) + ridge * np.dot(penalty, penalty) / 2
        derivative = (t * np.exp(z) - event) * ((raw > -30) & (raw < 30))
        return float(loss), design.T @ derivative + ridge * penalty

    initial = np.zeros(design.shape[1])
    initial[0] = np.log(max(event.sum(), 0.1) / t.sum())
    fit = minimize(objective, initial, jac=True, method="L-BFGS-B")
    if not fit.success:
        raise ValueError(f"Recovery fit failed: {fit.message}")
    return RecoveryModel(mean, scale, np.asarray(fit.x, float))


@dataclass(frozen=True)
class CapacitySolution:
    values: NDArray[np.float64]
    actions: NDArray[np.int64]
    limit: int
    capacity: int
    spread: float
    hedge_cost: float
    risk: float
    terminal_cost: float


def solve_capacity(
    limit: int = 3,
    capacity: int = 3,
    steps: int = 12,
    spread: float = 1.0,
    hedge_cost: float = 0.5,
    risk: float = 0.1,
    terminal_cost: float = 2.0,
) -> CapacitySolution:
    """Exact backward control for integer inventory/capacity and two flow regimes.

    Hedge first; a single signed customer opportunity then arrives. Regime persists
    with probability .85. Capacity replenishes by one with probability .2.
    """
    if (
        min(limit, steps) < 1
        or capacity < 0
        or not all(np.isfinite(v) and v >= 0 for v in [spread, hedge_cost, risk, terminal_cost])
    ):
        raise ValueError("Invalid finite-state capacity model.")
    values = np.zeros((steps + 1, 2 * limit + 1, capacity + 1, 2))
    actions = np.zeros((steps, 2 * limit + 1, capacity + 1, 2, 3), dtype=np.int64)
    for q in range(-limit, limit + 1):
        values[-1, q + limit, :, :] = -terminal_cost * abs(q)
    for t in range(steps - 1, -1, -1):
        for q in range(-limit, limit + 1):
            for k in range(capacity + 1):
                for regime in range(2):
                    best = -np.inf
                    for hedge in range(-min(k, limit), min(k, limit) + 1):
                        position = q + hedge
                        if abs(position) > limit:
                            continue
                        for bid in [0, 1]:
                            for ask in [0, 1]:
                                if (bid and position == limit) or (ask and position == -limit):
                                    continue
                                score = -hedge_cost * abs(hedge)
                                for flow, probability in [
                                    (-1, 0.2 if regime else 0.5),
                                    (1, 0.8 if regime else 0.5),
                                ]:
                                    active = bid if flow == 1 else ask
                                    next_q = position + active * flow
                                    reward = active * spread - risk * next_q**2
                                    for next_regime in range(2):
                                        pr = 0.85 if next_regime == regime else 0.15
                                        for refill, pk in [(0, 0.8), (1, 0.2)]:
                                            next_k = min(capacity, k - abs(hedge) + refill)
                                            score += (
                                                probability
                                                * pr
                                                * pk
                                                * (
                                                    reward
                                                    + values[
                                                        t + 1, next_q + limit, next_k, next_regime
                                                    ]
                                                )
                                            )
                                if score > best:
                                    best = score
                                    actions[t, q + limit, k, regime] = hedge, bid, ask
                    values[t, q + limit, k, regime] = best
    return CapacitySolution(
        values, actions, limit, capacity, spread, hedge_cost, risk, terminal_cost
    )


def evaluate_capacity(solution: CapacitySolution, seed: int, dynamic: bool = True) -> float:
    rng = np.random.default_rng(seed)
    q, k, regime, pnl = 0, solution.capacity, 0, 0.0
    for t in range(len(solution.actions)):
        if dynamic:
            hedge, bid, ask = map(int, solution.actions[t, q + solution.limit, k, regime])
        else:
            # A static buffer baseline uses a hedge only at the inventory boundary.
            hedge = -int(np.sign(q)) if abs(q) == solution.limit and k > 0 else 0
            position = q + hedge
            bid, ask = int(position < solution.limit), int(position > -solution.limit)
        q += hedge
        k -= abs(hedge)
        pnl -= solution.hedge_cost * abs(hedge)
        flow = 1 if rng.random() < (0.8 if regime else 0.5) else -1
        active = bid if flow == 1 else ask
        q += active * flow
        pnl += active * solution.spread - solution.risk * q * q
        regime = regime if rng.random() < 0.85 else 1 - regime
        k = min(solution.capacity, k + int(rng.random() < 0.2))
        if abs(q) > solution.limit or k < 0:
            raise AssertionError("Capacity policy left its feasible state space.")
    return float(pnl - solution.terminal_cost * abs(q))


def typed_decision(
    price_error: ArrayLike, fill_error: ArrayLike, latency_error: ArrayLike, hedge_error: ArrayLike
) -> NDArray[np.float64]:
    """Distinct nonnegative standardised errors map to four distinct controls."""
    errors = np.asarray([price_error, fill_error, latency_error, hedge_error], float)
    if not np.isfinite(errors).all() or np.any(errors < 0):
        raise ValueError("Error scores must be finite and nonnegative.")
    return np.asarray([errors[0], expit(-errors[1]) * 2, 1 / (1 + errors[2]), 1 / (1 + errors[3])])
