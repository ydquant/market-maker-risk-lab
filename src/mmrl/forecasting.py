"""Causal features and small fitted models with explicit label cutoffs."""

from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.optimize import minimize, minimize_scalar
from scipy.special import expit, logsumexp

from mmrl.core import Snapshot

FEATURES = ("imbalance", "spread", "side", "distance", "log_ahead", "volatility", "age")


@dataclass
class CausalFeatures:
    last: Snapshot | None = None
    variance_rate: float = 0.0
    last_delivery: int = -1

    def update(self, snapshot: Snapshot, delivered: int) -> bool:
        if delivered < snapshot.timestamp or delivered < self.last_delivery:
            raise ValueError("Features cannot receive future data or run backwards.")
        self.last_delivery = delivered
        if self.last is not None and snapshot.timestamp < self.last.timestamp:
            return False
        if snapshot.mid is not None and self.last is not None and self.last.mid is not None:
            dt = (snapshot.timestamp - self.last.timestamp) / 1e9
            if dt > 0:
                move = float(snapshot.mid - self.last.mid)
                weight = -np.expm1(-dt / 0.05)
                self.variance_rate = (1 - weight) * self.variance_rate + weight * move**2 / dt
        self.last = snapshot
        return True

    def vector(self, side: int, distance: float, ahead: float, now: int) -> NDArray[np.float64]:
        snap = self.last
        if snap is None or snap.mid is None or now < self.last_delivery:
            raise ValueError("A valid delivered book is required.")
        return np.array(
            [
                snap.imbalance,
                snap.asks[0][0] - snap.bids[0][0],
                side,
                distance,
                np.log1p(max(0, ahead)),
                np.sqrt(self.variance_rate),
                (now - snap.timestamp) / 1e9,
            ],
            dtype=float,
        )


@dataclass(frozen=True)
class FittedModel:
    mean: NDArray[np.float64]
    scale: NDArray[np.float64]
    coefficients: NDArray[np.float64]
    logistic: bool
    cutoff: int
    samples: int
    residual_scale: float
    precision: str = "float64"

    def __post_init__(self) -> None:
        if self.precision not in {"float64", "float32"}:
            raise ValueError("Unknown inference precision.")

    @classmethod
    def restore(cls, record: dict[str, Any]) -> "FittedModel":
        mean, scale, beta = (
            np.asarray(record[k], float) for k in ["mean", "scale", "coefficients"]
        )
        if (
            mean.ndim != 1
            or scale.shape != mean.shape
            or beta.shape != (len(mean) + 1,)
            or np.any(scale <= 0)
            or not all(np.isfinite(a).all() for a in [mean, scale, beta])
            or type(record["logistic"]) is not bool
            or not np.isfinite(record["residual_scale"])
            or record["residual_scale"] < 0
            or record["samples"] < 3
        ):
            raise ValueError("Invalid serialised model schema.")
        return cls(
            mean,
            scale,
            beta,
            record["logistic"],
            int(record["cutoff"]),
            int(record["samples"]),
            float(record["residual_scale"]),
            str(record.get("precision", "float64")),
        )

    def record(self) -> dict[str, object]:
        return {
            "mean": self.mean.tolist(),
            "scale": self.scale.tolist(),
            "coefficients": self.coefficients.tolist(),
            "logistic": self.logistic,
            "cutoff": self.cutoff,
            "samples": self.samples,
            "residual_scale": self.residual_scale,
            "precision": self.precision,
        }

    def predict(self, features: ArrayLike) -> NDArray[np.float64]:
        dtype = np.float32 if self.precision == "float32" else np.float64
        x = np.asarray(features, dtype=dtype)
        if x.ndim == 1:
            x = x[None, :]
        if x.ndim != 2 or x.shape[1] != len(self.mean) or not np.isfinite(x).all():
            raise ValueError("Prediction features have the wrong schema or contain missing values.")
        beta = self.coefficients.astype(dtype, copy=False)
        linear = (
            beta[0]
            + ((x - self.mean.astype(dtype, copy=False)) / self.scale.astype(dtype, copy=False))
            @ beta[1:]
        )
        return np.asarray(expit(linear) if self.logistic else linear, dtype=float)


def fit_model(
    features: ArrayLike,
    target: ArrayLike,
    times: ArrayLike,
    label_ends: ArrayLike,
    cutoff: int,
    *,
    logistic: bool = False,
    ridge: float = 1.0,
) -> FittedModel:
    x, y = np.asarray(features, dtype=float), np.asarray(target, dtype=float)
    start, end = np.asarray(times), np.asarray(label_ends)
    if (
        x.ndim != 2
        or len(x) < 3
        or y.shape != (len(x),)
        or start.shape != y.shape
        or end.shape != y.shape
    ):
        raise ValueError("Training arrays must have matching rows and at least three examples.")
    if (
        not all(np.isfinite(a).all() for a in [x, y, start, end])
        or not np.isfinite(ridge)
        or ridge <= 0
    ):
        raise ValueError("Training values must be finite and ridge strictly positive.")
    if np.any(end < start) or np.any(end >= cutoff) or np.any(start >= cutoff):
        raise ValueError("Every training label must have matured before the cutoff.")
    if logistic and np.any((y != 0) & (y != 1)):
        raise ValueError("Logistic targets must be zero or one.")
    mean, scale = x.mean(axis=0), x.std(axis=0)
    scale = np.maximum(scale, 1e-8)
    design = np.column_stack([np.ones(len(x)), (x - mean) / scale])
    penalty = np.eye(design.shape[1]) * ridge
    penalty[0, 0] = 0
    if logistic:

        def loss(beta: NDArray[np.float64]) -> tuple[float, NDArray[np.float64]]:
            z = design @ beta
            value = np.logaddexp(0, z).sum() - y @ z + 0.5 * beta @ penalty @ beta
            gradient = design.T @ (expit(z) - y) + penalty @ beta
            return float(value), gradient

        result = minimize(
            loss,
            np.zeros(design.shape[1]),
            jac=True,
            method="L-BFGS-B",
            options={"maxiter": 2000, "gtol": 1e-7},
        )
        if not result.success:
            raise ValueError(f"Logistic fit did not converge: {result.message}")
        coefficients = np.asarray(result.x, dtype=float)
        residual = y - expit(design @ coefficients)
    else:
        coefficients = np.linalg.solve(design.T @ design + penalty, design.T @ y)
        residual = y - design @ coefficients
    return FittedModel(
        mean,
        scale,
        coefficients,
        logistic,
        int(cutoff),
        len(x),
        float(np.sqrt(np.mean(residual**2))),
    )


EXECUTION_FEATURES = (
    "signed_imbalance",
    "absolute_imbalance",
    "imbalance_squared",
    "spread",
    "distance",
    "log_ahead",
    "volatility",
    "age",
    "imbalance_distance",
    "imbalance_queue",
    "distance_queue",
    "distance_squared",
)


def execution_features(features: ArrayLike) -> NDArray[np.float64]:
    """Side-aligned public features, invariant under bid/ask reflection."""
    x = np.atleast_2d(np.asarray(features, float))
    if x.ndim != 2 or x.shape[1] != len(FEATURES) or not np.isfinite(x).all():
        raise ValueError("Execution features require the seven finite public inputs.")
    imbalance, spread, side, distance, queue, volatility, age = x.T
    if not np.isin(side, [-1, 1]).all() or np.any(abs(imbalance) > 1):
        raise ValueError("Use signed sides and bounded imbalance.")
    signed = side * imbalance
    return np.column_stack(
        [
            signed,
            abs(imbalance),
            imbalance**2,
            spread,
            distance,
            queue,
            volatility,
            age,
            signed * distance,
            signed * queue,
            distance * queue,
            distance**2,
        ]
    )


@dataclass(frozen=True)
class Forecasts:
    fill: FittedModel
    markout: FittedModel
    ensemble: tuple[FittedModel, ...] = ()
    fill_ensemble: tuple[FittedModel, ...] = ()
    horizon_seconds: float = 0.02
    latency: FittedModel | None = None
    latency_ensemble: tuple[FittedModel, ...] = ()
    hedge: FittedModel | None = None
    hedge_ensemble: tuple[FittedModel, ...] = ()
    feature_map: str = "identity"

    def __post_init__(self) -> None:
        heads = [
            self.markout,
            *self.ensemble,
            *self.fill_ensemble,
            *self.latency_ensemble,
            *self.hedge_ensemble,
        ]
        if self.latency is not None:
            heads.append(self.latency)
        if self.hedge is not None:
            heads.append(self.hedge)
        if (
            self.feature_map not in {"identity", "execution"}
            or (self.feature_map == "execution" and len(self.fill.mean) != len(EXECUTION_FEATURES))
            or not self.fill.logistic
            or self.markout.logistic
            or not np.isfinite(self.horizon_seconds)
            or self.horizon_seconds <= 0
            or any(len(m.mean) != len(self.fill.mean) for m in heads)
        ):
            raise ValueError("Forecast schemas and target types must agree.")

    @classmethod
    def restore(cls, record: dict[str, Any]) -> "Forecasts":
        return cls(
            FittedModel.restore(record["fill"]),
            FittedModel.restore(record["markout"]),
            tuple(FittedModel.restore(m) for m in record["markout_ensemble"]),
            tuple(FittedModel.restore(m) for m in record["fill_ensemble"]),
            float(record["horizon_seconds"]),
            None if record.get("latency") is None else FittedModel.restore(record["latency"]),
            tuple(FittedModel.restore(m) for m in record.get("latency_ensemble", [])),
            None if record.get("hedge") is None else FittedModel.restore(record["hedge"]),
            tuple(FittedModel.restore(m) for m in record.get("hedge_ensemble", [])),
            str(record.get("feature_map", "identity")),
        )

    def record(self) -> dict[str, object]:
        return {
            **({"feature_map": self.feature_map} if self.feature_map != "identity" else {}),
            "feature_names": (
                list(EXECUTION_FEATURES)
                if self.feature_map == "execution"
                else list(FEATURES)
                if len(self.fill.mean) == len(FEATURES)
                else None
            ),
            "horizon_seconds": self.horizon_seconds,
            "fill": self.fill.record(),
            "markout": self.markout.record(),
            "markout_ensemble": [m.record() for m in self.ensemble],
            "fill_ensemble": [m.record() for m in self.fill_ensemble],
            "latency": None if self.latency is None else self.latency.record(),
            "latency_ensemble": [m.record() for m in self.latency_ensemble],
            "hedge": None if self.hedge is None else self.hedge.record(),
            "hedge_ensemble": [m.record() for m in self.hedge_ensemble],
        }

    def inputs(self, features: ArrayLike) -> NDArray[np.float64]:
        return (
            execution_features(features)
            if self.feature_map == "execution"
            else np.atleast_2d(np.asarray(features, float))
        )

    def auxiliary_errors(self, features: ArrayLike) -> NDArray[np.float64]:
        x = np.atleast_2d(np.asarray(features, float))
        hedge_x = x.copy()
        if x.shape[1] == len(FEATURES):
            # Hedge probes cross ten ticks beyond the touch, with no resting queue.
            # This proxy shares the quoting book state; the hedge decision uses its own book.
            hedge_x[:, 2] *= -1
            hedge_x[:, 3] = -(hedge_x[:, 1] / 2 + 10)
            hedge_x[:, 4] = 0
        x, hedge_x = self.inputs(x), self.inputs(hedge_x)
        columns = []
        for model, ensemble, inputs in [
            (self.latency, self.latency_ensemble, x),
            (self.hedge, self.hedge_ensemble, hedge_x),
        ]:
            spread = (
                np.std([member.predict(inputs) for member in ensemble], axis=0)
                if ensemble
                else np.zeros(len(x))
            )
            columns.append(spread / max(model.residual_scale if model else 1, 1e-3))
        return np.column_stack(columns)

    def predict_actions(self, features: ArrayLike) -> NDArray[np.float64]:
        """Batch probability, signed markout, price disagreement and fill disagreement."""
        x = self.inputs(features)
        price_error = (
            np.std([m.predict(x) for m in self.ensemble], axis=0)
            if self.ensemble
            else np.full(len(x), self.markout.residual_scale)
        )
        fill_error = (
            np.std([m.predict(x) for m in self.fill_ensemble], axis=0)
            if self.fill_ensemble
            else np.zeros(len(x))
        )
        return np.column_stack(
            [self.fill.predict(x), self.markout.predict(x), price_error, fill_error]
        )

    def fill_uncertainty(self, features: ArrayLike) -> float:
        features = self.inputs(features)
        return (
            float(np.std([float(m.predict(features)[0]) for m in self.fill_ensemble]))
            if self.fill_ensemble
            else 0.0
        )

    def estimate(self, features: ArrayLike) -> tuple[float, float, float]:
        features = self.inputs(features)
        probability = float(self.fill.predict(features)[0])
        markout = float(self.markout.predict(features)[0])
        predictions = [float(model.predict(features)[0]) for model in self.ensemble]
        disagreement = float(np.std(predictions)) if predictions else self.markout.residual_scale
        return probability, markout, disagreement


def fit_fill_intensity(
    distance: ArrayLike, exposure_seconds: ArrayLike, counts: ArrayLike
) -> tuple[float, float]:
    d, t, n = (
        np.asarray(distance, float),
        np.asarray(exposure_seconds, float),
        np.asarray(counts, float),
    )
    if (
        d.ndim != 1
        or t.shape != d.shape
        or n.shape != d.shape
        or len(d) < 2
        or not all(np.isfinite(a).all() for a in [d, t, n])
        or np.any(d < 0)
        or np.any(t <= 0)
        or np.any(n < 0)
        or np.any(n != np.floor(n))
        or n.sum() == 0
        or np.ptp(d) == 0
    ):
        raise ValueError(
            "Distinct distances, positive exposures and nonzero integer counts are required."
        )

    def profile(k: float) -> float:
        log_exposure = float(logsumexp(np.log(t) - k * d))
        log_arrival = np.log(n.sum()) - log_exposure
        return float(-np.sum(n * (log_arrival - k * d)) + n.sum())

    result = minimize_scalar(profile, bounds=(1e-5, 20), method="bounded")
    if not result.success:
        raise ValueError("Fill intensity calibration failed.")
    k = float(result.x)
    log_arrival = np.log(n.sum()) - float(logsumexp(np.log(t) - k * d))
    if log_arrival > np.log(np.finfo(float).max):
        raise ValueError("The fitted zero-distance intensity exceeds the numeric range.")
    return float(np.exp(log_arrival)), k


@dataclass
class TradeIntensity:
    """Exponential volume intensity in units/second, decayed by elapsed time."""

    rate: float = 0
    last: int = 0
    decay_seconds: float = 0.05

    def at(self, now: int) -> float:
        if now < self.last or self.decay_seconds <= 0:
            raise ValueError("Intensity time cannot run backwards; decay must be positive.")
        return self.rate * float(np.exp(-(now - self.last) / 1e9 / self.decay_seconds))

    def observe(self, quantity: int, now: int) -> None:
        if quantity < 0:
            raise ValueError("Observed volume cannot be negative.")
        self.rate = self.at(now) + quantity / self.decay_seconds
        self.last = now
