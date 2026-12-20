"""Finite-action quoting and queue values. Optimality is relative to these models."""

import math
from dataclasses import dataclass, field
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
    uniform_uncertainty: bool = False
    inventory_horizon: float = 0.2
    last_margin: float = field(default=0.0, init=False)

    def __post_init__(self) -> None:
        values = [
            self.inventory_budget,
            self.horizon,
            self.risk_aversion,
            self.uncertainty_weight,
            self.inventory_horizon,
        ]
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
        inventory_target: float = 0.0,
    ) -> QuoteDecision:
        snap = features.last
        if snap is None or snap.mid is None:
            raise ValueError("Quoting requires a delivered two-sided book.")
        mid, variance = float(snap.mid), features.variance_rate
        if not np.isfinite([inventory, inventory_target]).all():
            raise ValueError("Inventory and target must be finite.")
        risk_position = (inventory if risk_inventory is None else risk_inventory) - inventory_target
        loss_per_unit = 2.33 * np.sqrt(max(variance, 1) * self.horizon) + 1
        limit = (
            max(1, min(hard_limit, int(self.inventory_budget / loss_per_unit)))
            if self.adaptive
            else hard_limit
        )
        aversion = self.risk_aversion * (1 + abs(inventory) / max(limit, 1))
        actions: dict[int, list[tuple[int, int, float, float]]] = {1: [], -1: []}
        quotes = []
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
                quotes.append((side, distance, price, x))
        predictions = (
            self.forecasts.predict_actions(np.stack([quote[3] for quote in quotes]))
            if self.forecasts is not None and quotes
            else None
        )
        auxiliary = (
            self.forecasts.auxiliary_errors(np.stack([quote[3] for quote in quotes]))
            if self.forecasts is not None
            and quotes
            and (self.typed_uncertainty or self.uniform_uncertainty)
            else np.zeros((len(quotes), 2))
        )
        for index, (side, distance, price, _) in enumerate(quotes):
            probability, markout, uncertainty, fill_error = (
                predictions[index]
                if predictions is not None
                else (float(np.exp(-0.6 * distance)), 0.0, 0.0, 0.0)
            )
            if self.uniform_uncertainty and self.forecasts is not None:
                uncertainty += self.forecasts.markout.residual_scale * (
                    fill_error / max(self.forecasts.fill.residual_scale, 1e-3)
                    + auxiliary[index].sum()
                )
            stale_cost = np.sqrt(variance * cancel_delay) * 0.5 if self.latency_aware else 0.0
            for quantity in range(1, size + 1):
                if self.typed_uncertainty and quantity > max(1, int(size / (1 + 5 * fill_error))):
                    continue
                target = inventory + side * quantity
                hedge_limit = max(1, int(hard_limit / (1 + auxiliary[index, 1])))
                if (
                    self.typed_uncertainty
                    and abs(target) > hedge_limit
                    and abs(target) >= abs(inventory)
                ):
                    continue
                if abs(target) > limit and abs(target) >= abs(inventory):
                    continue
                edge = side * (mid - price) + markout - fee - stale_cost
                risk = (
                    aversion
                    * variance
                    * self.inventory_horizon
                    * ((risk_position + side * quantity) ** 2 - risk_position**2)
                    / 2
                )
                value = probability * (
                    quantity * (edge - self.uncertainty_weight * uncertainty) - risk
                )
                actions[side].append((price, quantity, float(value), float(probability)))
        best: QuoteDecision | None = None
        values = []
        for bid, buy_size, buy_value, buy_probability in actions[1]:
            for ask, sell_size, sell_value, sell_probability in actions[-1]:
                if buy_size and sell_size and bid >= ask:
                    continue
                # Correct the quadratic penalty when both independent side fills occur.
                cross = (
                    aversion
                    * variance
                    * self.inventory_horizon
                    * (buy_probability * sell_probability * buy_size * sell_size)
                )
                value = buy_value + sell_value + cross
                values.append(float(value))
                decision = QuoteDecision(bid, ask, buy_size, sell_size, value, limit)
                if best is None or value > best.value:
                    best = decision
        if best is None:
            raise AssertionError("The no-quote action must always be available.")
        ordered = sorted(values, reverse=True)
        self.last_margin = ordered[0] - ordered[1] if len(ordered) > 1 else float("inf")
        return best

    def quote_lifetime(self, features: CausalFeatures, now: int) -> float:
        if not self.typed_uncertainty or self.forecasts is None:
            return float("inf")
        x = features.vector(1, 1, 0, now)
        error = float(self.forecasts.auxiliary_errors(x)[0, 0])
        return self.horizon / (1 + error)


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
    impact: float = 0.0,
) -> int:
    if (
        not np.isfinite(
            [inventory, hedge, covariance, hedge_variance, cost, risk_weight, impact]
        ).all()
        or type(limit) is not int
        or hedge_variance <= 0
        or min(cost, risk_weight, limit, impact) < 0
    ):
        raise ValueError("Invalid hedge variance, cost or bound.")
    candidates = range(-limit, limit + 1)

    def objective(change: int) -> float:
        residual = hedge + change
        return (
            cost * abs(change)
            + impact * change**2 / 2
            + risk_weight
            * (hedge_variance * residual**2 + 2 * inventory * residual * covariance)
            / 2
        )

    return min(candidates, key=lambda u: (objective(u), abs(u)))


def queue_risk_cost(
    ahead: int, size: int, rate: float, horizon: float, inventory: float, side: int, penalty: float
) -> float:
    """Quadratic inventory increment under the capped Poisson fill distribution."""
    first = expected_queue_fill(ahead, size, rate, horizon)
    second = sum((2 * j - 1) * gammainc(ahead + j, rate * horizon) for j in range(1, size + 1))
    if side not in [-1, 1] or not np.isfinite(inventory + penalty) or penalty < 0:
        raise ValueError("Invalid inventory risk parameters.")
    return float(penalty * (2 * inventory * side * first + second) / 2)


def joint_quote_hedge(
    mid: float,
    inventory: int,
    hedge: int,
    variance: float,
    covariance: float,
    hedge_variance: float,
    hedge_cost: float,
    impact: float,
    risk_weight: float,
    size: int,
    inventory_limit: int,
    hedge_limit: int,
    max_distance: int = 4,
) -> QuoteDecision:
    """One-step joint quote/hedge problem with four independent fill outcomes.

    Costs and variances are in quote-tick units. This is a declared local model,
    not an optimal policy for the whole asynchronous exchange.
    """
    if (
        not np.isfinite(
            [mid, variance, covariance, hedge_variance, hedge_cost, impact, risk_weight]
        ).all()
        or mid <= 0
        or min(variance, hedge_variance, hedge_cost, impact, risk_weight) < 0
        or any(
            type(x) is not int or x < 0 for x in [size, inventory_limit, hedge_limit, max_distance]
        )
        or covariance**2 > variance * hedge_variance + 1e-8
    ):
        raise ValueError("Invalid joint control inputs or covariance.")
    actions = [(0, 0)] + [(d, n) for d in range(1, max_distance + 1) for n in range(1, size + 1)]
    best: QuoteDecision | None = None
    cache: dict[int, float] = {}

    def hedge_value(position: int) -> float:
        if position not in cache:
            cache[position] = min(
                hedge_cost * abs(u)
                + impact * u**2 / 2
                + risk_weight
                * (
                    variance * position**2
                    + hedge_variance * (hedge + u) ** 2
                    + 2 * covariance * position * (hedge + u)
                )
                / 2
                for u in range(-hedge_limit, hedge_limit + 1)
            )
        return cache[position]

    reference = hedge_value(inventory)
    for bd, buy in actions:
        for ad, sell in actions:
            if max(abs(inventory + buy), abs(inventory - sell)) > inventory_limit:
                continue
            pb, pa = math.exp(-0.6 * bd) if buy else 0.0, math.exp(-0.6 * ad) if sell else 0.0
            value = 0.0
            for b, a in [(0, 0), (1, 0), (0, 1), (1, 1)]:
                probability = (pb if b else 1 - pb) * (pa if a else 1 - pa)
                value += probability * (
                    b * buy * (mid - math.floor(mid - bd))
                    + a * sell * (math.ceil(mid + ad) - mid)
                    - hedge_value(inventory + b * buy - a * sell)
                    + reference
                )
            decision = QuoteDecision(
                max(1, math.floor(mid - bd)), math.ceil(mid + ad), buy, sell, value, inventory_limit
            )
            if best is None or value > best.value:
                best = decision
    if best is None:
        raise ValueError("Initial joint inventory is outside the configured limit.")
    return best
