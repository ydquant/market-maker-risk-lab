"""Known-optimum controls and diagnostics with explicit objectives."""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import product
from typing import Any

import numpy as np
from numpy.typing import NDArray


@dataclass(frozen=True)
class QuoteMDP:
    horizon: int = 8
    limit: int = 2
    arrival: float = 0.3
    decay: float = 0.7
    fee: float = 0.05
    running_risk: float = 0.01
    terminal_risk: float = 0.2

    def __post_init__(self) -> None:
        if (
            type(self.horizon) is not int
            or type(self.limit) is not int
            or min(self.horizon, self.limit) < 1
            or not np.isfinite(
                [self.arrival, self.decay, self.fee, self.running_risk, self.terminal_risk]
            ).all()
            or not 0 <= self.arrival <= 1
            or min(self.decay, self.fee, self.running_risk, self.terminal_risk) < 0
        ):
            raise ValueError("Invalid controlled market.")

    def actions(self, inventory: int) -> list[tuple[int, int]]:
        # -1 is withdrawal; distances 0,1,2 are actual supplied quotes.
        return list(
            product(
                [-1] if inventory == self.limit else [-1, 0, 1, 2],
                [-1] if inventory == -self.limit else [-1, 0, 1, 2],
            )
        )

    def outcomes(self, inventory: int, action: tuple[int, int]) -> list[tuple[float, int, float]]:
        if not -self.limit <= inventory <= self.limit or action not in self.actions(inventory):
            raise ValueError("An action exceeds the controlled inventory box.")
        bid, ask = action
        pb, pa = [0.0 if d < 0 else self.arrival * math.exp(-self.decay * d) for d in action]
        return [
            (
                (pb if b else 1 - pb) * (pa if a else 1 - pa),
                inventory + b - a,
                b * (bid - self.fee) + a * (ask - self.fee) - self.running_risk * inventory**2,
            )
            for b, a in product([0, 1], repeat=2)
        ]


def solve_quote_mdp(market: QuoteMDP) -> tuple[NDArray[np.float64], NDArray[np.int64]]:
    values = np.zeros((market.horizon + 1, 2 * market.limit + 1))
    policy = np.zeros((market.horizon, 2 * market.limit + 1, 2), dtype=np.int64)
    values[-1] = -market.terminal_risk * np.arange(-market.limit, market.limit + 1) ** 2
    for t in range(market.horizon - 1, -1, -1):
        for q in range(-market.limit, market.limit + 1):
            candidates = [
                (
                    sum(
                        p * (r + values[t + 1, nxt + market.limit])
                        for p, nxt, r in market.outcomes(q, action)
                        if p > 0
                    ),
                    action,
                )
                for action in market.actions(q)
            ]
            value, action = max(candidates, key=lambda x: x[0])
            values[t, q + market.limit], policy[t, q + market.limit] = value, action
    return values, policy


def evaluate_quote_policy(market: QuoteMDP, policy: NDArray[np.int64]) -> float:
    if policy.shape != (market.horizon, 2 * market.limit + 1, 2):
        raise ValueError("Policy shape does not match the controlled market.")
    value = -market.terminal_risk * np.arange(-market.limit, market.limit + 1, dtype=float) ** 2
    for t in range(market.horizon - 1, -1, -1):
        value = np.array(
            [
                sum(
                    p * (r + value[nxt + market.limit])
                    for p, nxt, r in market.outcomes(
                        q,
                        (int(policy[t, q + market.limit, 0]), int(policy[t, q + market.limit, 1])),
                    )
                    if p > 0
                )
                for q in range(-market.limit, market.limit + 1)
            ]
        )
    return float(value[market.limit])


def learn_quote_mdp(market: QuoteMDP, updates: int = 100000, seed: int = 1) -> dict[str, Any]:
    """Off-policy tabular Q learning with a generative training oracle.

    Uniform state/action queries within backward time stages cover rare boundary
    states. This access is more
    generous than a historical replay; it is a controlled learning benchmark.
    """
    if type(updates) is not int or updates < 1 or type(seed) is not int or seed < 0:
        raise ValueError("Positive updates and a nonnegative seed are required.")
    rng = np.random.default_rng(seed)
    q_values = np.zeros((market.horizon + 1, 2 * market.limit + 1, 4, 4))
    q_values[-1] = -market.terminal_risk * (
        np.arange(-market.limit, market.limit + 1)[:, None, None] ** 2
    )
    counts = np.zeros_like(q_values)
    for iteration in range(updates):
        # Backward stages freeze the already-trained continuation layer.
        t = (updates - 1 - iteration) * market.horizon // updates
        q = int(rng.integers(-market.limit, market.limit + 1))
        actions = market.actions(q)
        action = actions[int(rng.integers(len(actions)))]
        outcomes = market.outcomes(q, action)
        index = int(rng.choice(4, p=[outcome[0] for outcome in outcomes]))
        _, nxt, reward = outcomes[index]
        future = max(
            q_values[t + 1, nxt + market.limit, b + 1, a + 1] for b, a in market.actions(nxt)
        )
        key = (t, q + market.limit, action[0] + 1, action[1] + 1)
        counts[key] += 1
        alpha = 1 / counts[key]
        q_values[key] += alpha * (reward + future - q_values[key])
    policy = np.zeros((market.horizon, 2 * market.limit + 1, 2), dtype=np.int64)
    for t in range(market.horizon):
        for q in range(-market.limit, market.limit + 1):
            policy[t, q + market.limit] = max(
                market.actions(q), key=lambda a: q_values[t, q + market.limit, a[0] + 1, a[1] + 1]
            )
    optimal, _ = solve_quote_mdp(market)
    learned_value = evaluate_quote_policy(market, policy)
    return {
        "updates": updates,
        "seed": seed,
        "policy": policy.tolist(),
        "optimal_value": float(optimal[0, market.limit]),
        "learned_value": learned_value,
        "exact_regret": float(optimal[0, market.limit] - learned_value),
    }


def sequence_statistics(values: list[float]) -> dict[str, float | int]:
    x = np.asarray(values, dtype=float)
    if x.ndim != 1 or not np.isfinite(x).all():
        raise ValueError("Statistics need a finite vector.")
    if not len(x):
        return {"count": 0, "mean": 0.0, "std": 0.0, "p01": 0.0, "p99": 0.0, "lag1": 0.0}
    std = float(x.std())
    lag = 0.0
    if len(x) > 2 and x[:-1].std() > 0 and x[1:].std() > 0:
        lag = float(np.corrcoef(x[:-1], x[1:])[0, 1])
    return {
        "count": len(x),
        "mean": float(x.mean()),
        "std": std,
        "p01": float(np.quantile(x, 0.01)),
        "p99": float(np.quantile(x, 0.99)),
        "lag1": lag,
    }


def compare_distributions(reference: list[float], candidate: list[float]) -> dict[str, float]:
    """Exact 1D empirical Wasserstein distance, allowing unequal sample counts."""
    from scipy.stats import wasserstein_distance

    if not reference or not candidate:
        raise ValueError("Distribution comparison requires both samples.")
    sequence_statistics(reference)
    sequence_statistics(candidate)
    return {
        "wasserstein": float(wasserstein_distance(reference, candidate)),
        "mean_shift": float(np.mean(candidate) - np.mean(reference)),
    }


def pareto_front(points: Sequence[tuple[float, ...]]) -> list[int]:
    """Indices not weakly dominated when every supplied objective is maximised."""
    if not points or len({len(p) for p in points}) != 1 or not np.isfinite(points).all():
        raise ValueError("A frontier needs finite equally sized objective vectors.")
    return [
        i
        for i, point in enumerate(points)
        if not any(
            all(a >= b for a, b in zip(other, point, strict=True))
            and any(a > b for a, b in zip(other, point, strict=True))
            for j, other in enumerate(points)
            if j != i
        )
    ]
