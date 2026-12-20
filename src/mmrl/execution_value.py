"""Execution-conditioned forecasts and quote value, with explicit target conventions."""

import math
from dataclasses import dataclass, replace
from typing import Any

import numpy as np

from mmrl.control import OptimalQuoter, QuoteDecision
from mmrl.empirical import vector
from mmrl.execution import ReplaySettings
from mmrl.feed import BookPoint, FeedEvent, OrderBook
from mmrl.forecasting import (
    EXECUTION_FEATURES,
    CausalFeatures,
    FittedModel,
    Forecasts,
    execution_features,
    fit_model,
)
from mmrl.improvement import DiagnosedReplay


def fit_execution_heads(
    rows: list[dict[str, Any]], cutoff: int, *, feature_map: str = "execution"
) -> Forecasts:
    """Synthetic probe markouts are changes from the decision midpoint, before edge."""
    if feature_map not in {"execution", "identity"}:
        raise ValueError("Choose the registered identity or execution feature map.")
    if any(r["end"] >= cutoff or r["end"] < r["start"] for r in rows):
        raise ValueError("Every execution label must mature before fitting.")
    filled = [r for r in rows if r["markout"] is not None]

    def fit(group: list[dict[str, Any]], target: str, logistic: bool) -> FittedModel:
        inputs = [r["features"] for r in group]
        return fit_model(
            execution_features(inputs) if feature_map == "execution" else inputs,
            [r[target] for r in group],
            [r["start"] for r in group],
            [r["end"] for r in group],
            cutoff,
            logistic=logistic,
            ridge=10,
        )

    return Forecasts(
        fit(rows, "filled", True), fit(filled, "markout", False), feature_map=feature_map
    )


def shrink_markout(model: Forecasts, weight: float) -> Forecasts:
    if not math.isfinite(weight) or not 0 <= weight <= 1:
        raise ValueError("Shrinkage must lie in [0, 1].")
    if model.ensemble:
        raise ValueError("Use a single frozen markout head for this ablation.")
    return replace(
        model,
        markout=replace(
            model.markout,
            coefficients=weight * model.markout.coefficients,
            residual_scale=weight * model.markout.residual_scale,
        ),
    )


def fit_observational_value(probes: list[dict[str, Any]], cutoff: int) -> dict[str, Any]:
    """Observed-order labels already include spread edge; do not add it again."""
    train = [r for r in probes if r["end"] < cutoff]
    filled = [r for r in train if r["markout_ticks"] is not None]

    def fit(group: list[dict[str, Any]], target: str, logistic: bool) -> FittedModel:
        return fit_model(
            execution_features([r["features"] for r in group]),
            [r[target] for r in group],
            [r["start"] for r in group],
            [r["end"] for r in group],
            cutoff,
            logistic=logistic,
            ridge=10,
        )

    return dict(
        target_kind="fill_markout_total_ticks",
        fill=fit(train, "target", True).record(),
        value=fit(filled, "markout_ticks", False).record(),
        cutoff=cutoff,
        training_orders=len(train),
        training_fills=len(filled),
        target="Signed later midpoint minus fill price; includes edge, excludes fees.",
        boundary="Other participants' observational outcomes, not own-order causal labels.",
    )


def pair_value(
    buy_probability: float,
    sell_probability: float,
    buy_markout: float,
    sell_markout: float,
    inventory: float,
    fee: float,
    penalty: float,
) -> float:
    """Expected net markout minus a quadratic inventory increment, in tick units."""
    if (
        not np.isfinite(
            [buy_probability, sell_probability, buy_markout, sell_markout, inventory, fee, penalty]
        ).all()
        or not 0 <= buy_probability <= 1
        or not 0 <= sell_probability <= 1
        or min(fee, penalty) < 0
    ):
        raise ValueError("Finite values, valid probabilities and nonnegative costs required.")
    expected_square_change = (
        buy_probability * (2 * inventory + 1)
        + sell_probability * (1 - 2 * inventory)
        - 2 * buy_probability * sell_probability
    )
    return (
        buy_probability * (buy_markout - fee)
        + sell_probability * (sell_markout - fee)
        - penalty * expected_square_change / 2
    )


@dataclass
class VolatilityRiskQuoter(OptimalQuoter):
    """Use delivered volatility to adjust risk, preserving the original quote objective."""

    volatility_anchor: float = 1.0

    def __post_init__(self) -> None:
        super().__post_init__()
        if not math.isfinite(self.volatility_anchor) or self.volatility_anchor <= 0:
            raise ValueError("The training-derived volatility anchor must be positive.")

    def coefficient(self, variance: float) -> float:
        if not math.isfinite(variance) or variance < 0:
            raise ValueError("Delivered variance must be finite and nonnegative.")
        root = math.sqrt(variance)
        return 0.01 + 0.09 * (root / math.hypot(root, self.volatility_anchor)) ** 2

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
        original = self.risk_aversion
        self.risk_aversion = self.coefficient(features.variance_rate)
        try:
            return super().choose(
                features,
                now,
                inventory,
                hard_limit,
                size,
                fee,
                cancel_delay,
                risk_inventory,
                inventory_target,
            )
        finally:
            self.risk_aversion = original


class ExecutionValueReplay(DiagnosedReplay):
    """Change quote decisions only; keep historical matching, latency and risk intact."""

    def __init__(
        self,
        settings: ReplaySettings,
        mode: str,
        model: dict[str, Any],
        *,
        weight: float = 1,
        penalty: float = 0.15,
    ):
        super().__init__(settings, mode)
        if (
            not np.isfinite([weight, penalty]).all()
            or not 0 <= weight <= 1
            or penalty < 0
            or model["cutoff"] > settings.start_ns
        ):
            raise ValueError("Use frozen, pre-evaluation models and bounded control weights.")
        self.fill_head = FittedModel.restore(model["fill"])
        self.value_head = FittedModel.restore(model["value"])
        if (
            model.get("target_kind") != "fill_markout_total_ticks"
            or not self.fill_head.logistic
            or self.value_head.logistic
            or len(self.fill_head.mean) != len(EXECUTION_FEATURES)
            or len(self.value_head.mean) != len(EXECUTION_FEATURES)
            or self.fill_head.cutoff != model["cutoff"]
            or self.value_head.cutoff != model["cutoff"]
        ):
            raise ValueError("Quote value requires matching conditional total-markout heads.")
        self.weight, self.penalty = weight, penalty
        self.variance_rate = 0.0
        self.last_public: BookPoint | None = None

    def update(self, point: BookPoint, batch: tuple[FeedEvent, ...], book: OrderBook) -> None:
        previous = self.last_public
        if point.snapshot:
            self.variance_rate = 0.0
        elif (
            previous is not None
            and previous.mid is not None
            and point.mid is not None
            and point.recv_ns > previous.recv_ns
        ):
            dt = (point.recv_ns - previous.recv_ns) / 1e9
            w = -math.expm1(-dt / 0.05)
            self.variance_rate = (1 - w) * self.variance_rate + w * (
                point.mid - previous.mid
            ) ** 2 / dt
        self.last_public = point
        super().update(point, batch, book)

    def prices(self, point: BookPoint, now: int) -> list[tuple[str, int]]:
        assert point.mid is not None
        actions = []
        for side, levels in [("B", point.bids), ("A", point.asks)]:
            for offset in range(4):
                sign = 1 if side == "B" else -1
                price = levels[0][0] - sign * offset
                ahead = sum(q for p, q in levels if p == price)
                actions.append((side, price, vector(point, side, price, ahead, self.variance_rate)))
        x = execution_features([a[2] for a in actions])
        probability, value = self.fill_head.predict(x), self.value_head.predict(x)
        # A zero-weight ablation uses mechanical edge; conditional value already includes it.
        edges = np.array([(1 if s == "B" else -1) * (point.mid - p) for s, p, _ in actions])
        markouts = (1 - self.weight) * edges + self.weight * value
        fee = self.settings.maker_fee_cents / self.settings.tick_value_cents
        best, best_value = (0, 4), -math.inf
        for bid in range(4):
            for ask in range(4, 8):
                value_pair = pair_value(
                    float(probability[bid]),
                    float(probability[ask]),
                    float(markouts[bid]),
                    float(markouts[ask]),
                    self.local_position,
                    fee,
                    self.penalty,
                )
                if value_pair > best_value:
                    best, best_value = (bid, ask), value_pair
        return [(actions[i][0], actions[i][1]) for i in best]
