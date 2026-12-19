"""Analytical benchmarks. These assumptions are narrower than the exchange model."""

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray


def finite(*values: float) -> None:
    if not all(math.isfinite(x) for x in values):
        raise ValueError("Model inputs must be finite.")


def avellaneda_stoikov(
    mid: float, inventory: float, variance_rate: float, horizon: float, gamma: float, k: float
) -> tuple[float, float]:
    """Return reservation price and full approximate spread for unit orders."""
    finite(mid, inventory, variance_rate, horizon, gamma, k)
    if min(variance_rate, horizon, gamma) < 0 or k <= 0:
        raise ValueError("Variance, horizon and gamma are nonnegative; k is positive.")
    liquidity_spread = 2 / k if gamma == 0 else 2 * math.log1p(gamma / k) / gamma
    return (
        mid - inventory * gamma * variance_rate * horizon,
        gamma * variance_rate * horizon + liquidity_spread,
    )


@dataclass(frozen=True)
class HJBSolution:
    inventory: NDArray[np.int64]
    values: NDArray[np.float64]
    bid_distance: NDArray[np.float64]
    ask_distance: NDArray[np.float64]
    dt: float


def inventory_hjb(
    limit: int,
    steps: int,
    horizon: float,
    distances: list[float],
    arrival: float = 1.0,
    k: float = 1.0,
    penalty: float = 0.1,
    terminal_penalty: float = 0.5,
    fee: float = 0.0,
    drift: float = 0.0,
    allow_withdrawal: bool = False,
) -> HJBSolution:
    """Solve the blueprint's discrete, unit-size expected-P&L control problem.

    A missing side has no arrival. This is separate from exponential utility AS.
    """
    finite(horizon, arrival, k, penalty, terminal_penalty, fee, drift, *distances)
    if type(limit) is not int or type(steps) is not int or limit < 1 or steps < 1:
        raise ValueError("Inventory limit and time steps must be positive integers.")
    if min(horizon, arrival, penalty, terminal_penalty) < 0 or k <= 0:
        raise ValueError("Invalid HJB parameters.")
    if not distances or min(distances) < 0:
        raise ValueError("Provide nonnegative quote distances.")
    delta = np.asarray(distances, dtype=float)
    rate = arrival * np.exp(-k * delta)
    dt = horizon / steps
    if 2 * float(rate.max()) * dt > 1 + 1e-12:
        raise ValueError("Refine time steps: the total transition probability exceeds one.")
    q = np.arange(-limit, limit + 1, dtype=np.int64)
    value = np.zeros((steps + 1, len(q)))
    value[-1] = -terminal_penalty * q.astype(float) ** 2
    bid = np.full((steps, len(q)), np.nan)
    ask = bid.copy()
    for t in range(steps - 1, -1, -1):
        nxt = value[t + 1]
        for j, position in enumerate(q):
            gain = float(position * drift - penalty * position**2)
            if j + 1 < len(q):
                scores = rate * (delta - fee + nxt[j + 1] - nxt[j])
                chosen = int(scores.argmax())
                if not allow_withdrawal or scores[chosen] > 0:
                    bid[t, j] = delta[chosen]
                    gain += float(scores[chosen])
            if j > 0:
                scores = rate * (delta - fee + nxt[j - 1] - nxt[j])
                chosen = int(scores.argmax())
                if not allow_withdrawal or scores[chosen] > 0:
                    ask[t, j] = delta[chosen]
                    gain += float(scores[chosen])
            value[t, j] = nxt[j] + dt * gain
    return HJBSolution(q, value, bid, ask, dt)


def minimum_variance_hedge(inventory: float, covariance: float, hedge_variance: float) -> float:
    finite(inventory, covariance, hedge_variance)
    if hedge_variance <= 0:
        raise ValueError("Hedge variance must be positive.")
    return -inventory * covariance / hedge_variance


def any_fill_probability(rate: float, horizon: float) -> float:
    finite(rate, horizon)
    if min(rate, horizon) < 0:
        raise ValueError("Rate and horizon cannot be negative.")
    return -math.expm1(-rate * horizon)


def queue_fill(volume: int, ahead: int, remaining: int) -> int:
    if min(volume, ahead, remaining) < 0:
        raise ValueError("Queue sizes cannot be negative.")
    return min(remaining, max(0, volume - ahead))
