"""Finite-action quoting and queue values. Optimality is relative to these models."""

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from scipy.special import gammainc

from mmrl.forecasting import CausalFeatures, Forecasts


@lru_cache(maxsize=4096)
def expected_queue_fill(ahead: int, size: int, rate: float, horizon: float) -> float:
    """E[min(size, (N-ahead)+)] for unit-volume Poisson consumption N."""
    if (
        type(ahead) is not int
        or type(size) is not int
        or min(ahead, size, rate, horizon) < 0
        or not np.isfinite(rate + horizon)
    ):
        raise ValueError("Queue inputs must be finite and nonnegative.")
    return float(sum(gammainc(ahead + j, rate * horizon) for j in range(1, size + 1)))


@dataclass(frozen=True)
class QuoteDecision:
    bid: int
    ask: int
    bid_size: int
    ask_size: int
    value: float
    soft_limit: int


@dataclass
class OptimalQuoter:
    forecasts: Forecasts | None = None
    inventory_budget: float = 80.0
    horizon: float = 0.02
    risk_aversion: float = 0.03
    uncertainty_weight: float = 0.0
    latency_aware: bool = False
    adaptive: bool = False
    max_distance: int = 4
    typed_uncertainty: bool = False

    def __post_init__(self) -> None:
        values = [self.inventory_budget, self.horizon, self.risk_aversion, self.uncertainty_weight]
        if (
            not np.isfinite(values).all()
            or min(values) < 0
            or self.horizon == 0
            or self.max_distance < 0
        ):
            raise ValueError("Invalid quoting horizon or risk parameters.")
        if self.forecasts is not None and not np.isclose(
            self.horizon, self.forecasts.horizon_seconds
        ):
            raise ValueError("The quoting and forecast label horizons must agree.")

    def choose(
        self,
        features: CausalFeatures,
        now: int,
        inventory: float,
        hard_limit: int,
        size: int,
        fee: float,
        cancel_delay: float,
        risk_inventory: float | None = None,
    ) -> QuoteDecision:
        snap = features.last
        if snap is None or snap.mid is None:
            raise ValueError("Quoting requires a delivered two-sided book.")
        mid, variance = float(snap.mid), features.variance_rate
        risk_position = inventory if risk_inventory is None else risk_inventory
        loss_per_unit = 2.33 * np.sqrt(max(variance, 1) * self.horizon) + 1
        limit = (
            max(1, min(hard_limit, int(self.inventory_budget / loss_per_unit)))
            if self.adaptive
            else hard_limit
        )
        aversion = self.risk_aversion * (1 + abs(inventory) / max(limit, 1))
        actions: dict[int, list[tuple[int, int, float, float]]] = {1: [], -1: []}
        for side in [1, -1]:
            actions[side].append(
                (int(np.floor(mid)) if side == 1 else int(np.ceil(mid)), 0, 0.0, 0.0)
            )
            for distance in range(self.max_distance + 1):
                price = int(np.floor(mid - distance)) if side == 1 else int(np.ceil(mid + distance))
                if (
                    price < 1
                    or (side == 1 and price >= snap.asks[0][0])
                    or (side == -1 and price <= snap.bids[0][0])
                ):
                    continue
                levels = snap.bids if side == 1 else snap.asks
                ahead = sum(q for p, q in levels if p == price)
                x = features.vector(side, side * (mid - price), ahead, now)
                probability, markout, uncertainty = (
                    self.forecasts.estimate(x)
                    if self.forecasts
                    else (float(np.exp(-0.6 * distance)), 0.0, 0.0)
                )
                stale_cost = np.sqrt(variance * cancel_delay) * 0.5 if self.latency_aware else 0.0
                for quantity in range(1, size + 1):
                    if self.typed_uncertainty and self.forecasts is not None:
                        fill_error = self.forecasts.fill_uncertainty(x)
                        if quantity > max(1, int(size / (1 + 5 * fill_error))):
                            continue
                    target = inventory + side * quantity
                    # Permit reducing an existing exposure above a newly shrunken soft limit.
                    if abs(target) > limit and abs(target) >= abs(inventory):
                        continue
                    edge = side * (mid - price) + markout - fee - stale_cost
                    risk = (
                        aversion
                        * variance
                        * self.horizon
                        * ((risk_position + side * quantity) ** 2 - risk_position**2)
                        / 2
                    )
                    value = probability * (
                        quantity * (edge - self.uncertainty_weight * uncertainty) - risk
                    )
                    actions[side].append((price, quantity, float(value), probability))
        best: QuoteDecision | None = None
        for bid, buy_size, buy_value, buy_probability in actions[1]:
            for ask, sell_size, sell_value, sell_probability in actions[-1]:
                if buy_size and sell_size and bid >= ask:
                    continue
                # Correct the quadratic penalty when both independent side fills occur.
                cross = (
                    aversion
                    * variance
                    * self.horizon
                    * (buy_probability * sell_probability * buy_size * sell_size)
                )
                value = buy_value + sell_value + cross
                decision = QuoteDecision(bid, ask, buy_size, sell_size, value, limit)
                if best is None or value > best.value:
                    best = decision
        if best is None:
            raise AssertionError("The no-quote action must always be available.")
        return best


def keep_order_value(
    ahead: int,
    remaining: int,
    rate: float,
    horizon: float,
    edge_per_unit: float,
    inventory_cost: float,
    harmful_rate: float,
    cancellation_delay: float,
) -> float:
    filled = expected_queue_fill(ahead, remaining, rate, horizon)
    if min(harmful_rate, cancellation_delay) < 0:
        raise ValueError("Hazard and cancellation delay cannot be negative.")
    stale = -np.expm1(-harmful_rate * cancellation_delay)
    return filled * edge_per_unit - inventory_cost - float(stale) * remaining


def choose_hedge(
    inventory: float,
    hedge: int,
    covariance: float,
    hedge_variance: float,
    cost: float,
    risk_weight: float,
    limit: int,
) -> int:
    if (
        not np.isfinite([inventory, hedge, covariance, hedge_variance, cost, risk_weight]).all()
        or type(limit) is not int
        or hedge_variance <= 0
        or min(cost, risk_weight, limit) < 0
    ):
        raise ValueError("Invalid hedge variance, cost or bound.")
    candidates = range(-limit, limit + 1)

    def objective(change: int) -> float:
        residual = hedge + change
        return (
            cost * abs(change)
            + risk_weight
            * (hedge_variance * residual**2 + 2 * inventory * residual * covariance)
            / 2
        )

    return min(candidates, key=lambda u: (objective(u), abs(u)))
