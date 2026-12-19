"""Small research building blocks. Their economic value is not yet established."""

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from mmrl.models import any_fill_probability, finite


def admit_inventory(
    exit_failure_upper: float, exit_loss_es: float, max_failure: float, loss_budget: float
) -> bool:
    finite(exit_failure_upper, exit_loss_es, max_failure, loss_budget)
    if not 0 <= exit_failure_upper <= 1 or not 0 <= max_failure <= 1 or loss_budget < 0:
        raise ValueError("Invalid exit-risk bounds.")
    return exit_failure_upper <= max_failure and exit_loss_es <= loss_budget


def joint_stress(
    seed: int, samples: int, coupled: bool = True
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Uncoupling preserves both empirical marginals exactly by permutation."""
    if samples < 1:
        raise ValueError("Provide a positive sample count.")
    rng = np.random.default_rng(seed)
    latent = rng.normal(size=samples)
    latency = np.exp(0.5 * latent + 0.15 * rng.normal(size=samples))
    depth = np.exp(-0.5 * latent + 0.15 * rng.normal(size=samples))
    return latency, depth if coupled else rng.permutation(depth)


@dataclass(frozen=True)
class Intervention:
    extra_spread: float
    size_multiplier: float
    max_quote_age: float
    inventory_multiplier: float


def typed_intervention(price: float, fill: float, latency: float, hedge: float) -> Intervention:
    finite(price, fill, latency, hedge)
    if min(price, fill, latency, hedge) < 0:
        raise ValueError("Use calibrated nonnegative uncertainty scores.")
    return Intervention(price, 1 / (1 + fill), 1 / (1 + latency), 1 / (1 + hedge))


def recovery_probability(hazard: float, horizon: float) -> float:
    return any_fill_probability(hazard, horizon)


@dataclass
class HedgeCapacity:
    maximum: float
    available: float

    def __post_init__(self) -> None:
        finite(self.maximum, self.available)
        if not 0 <= self.available <= self.maximum:
            raise ValueError("Capacity must lie between zero and its maximum.")

    def use(self, amount: float) -> None:
        finite(amount)
        if not 0 <= amount <= self.available:
            raise ValueError("The hedge exceeds remaining capacity.")
        self.available -= amount

    def replenish(self, rate: float, elapsed: float) -> None:
        finite(rate, elapsed)
        if min(rate, elapsed) < 0:
            raise ValueError("Replenishment and elapsed time must be nonnegative.")
        self.available = min(self.maximum, self.available + rate * elapsed)

    def shadow_cost(self, used: float, coefficient: float) -> float:
        finite(used, coefficient)
        if min(used, coefficient) < 0 or used > self.available:
            raise ValueError("Invalid capacity cost inputs.")
        # A proposed convex scarcity penalty, not a solved dynamic value function.
        return coefficient * used / max(self.available, math.ulp(1.0))
