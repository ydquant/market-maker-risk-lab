"""Causal exit admission and liquidity-recovery state shared by executable policies."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import numpy as np

from mmrl.core import Snapshot
from mmrl.research_models import CapacitySolution, ExitRiskModel, RecoveryModel, solve_capacity

if TYPE_CHECKING:
    from mmrl.simulation import Simulation


def exit_features(sim: "Simulation", symbol: str, position: int) -> list[float]:
    snap = sim.observed.get(symbol)
    levels = () if snap is None else (snap.bids if position >= 0 else snap.asks)
    depth = sum(q for _, q in levels)
    spread = 0 if snap is None or snap.mid is None else snap.asks[0][0] - snap.bids[0][0]
    pending = sum(
        o.reservation.remaining for o in sim.local_orders.values() if o.reservation.symbol == symbol
    )
    return [
        abs(position),
        np.log1p(depth),
        float(spread),
        np.sqrt(sim.features[symbol].variance_rate),
        0 if snap is None else (sim.now - snap.timestamp) / 1e9,
        sim.estimated_cancel_delay,
        float(pending),
    ]


@dataclass
class RecoveryTracker:
    depth: float = 0
    spread: float = 2
    active: bool = False
    started: int = 0
    last_time: int = -1
    last_exchange: int = -1
    frozen_depth: float = 1
    frozen_spread: float = 2
    stable: int = 0
    previous: list[float] | None = None
    rows: list[dict[str, Any]] = field(default_factory=list)
    shocks: int = 0
    recoveries: int = 0

    def features(self, book: Snapshot, now: int, volatility: float) -> list[float]:
        depth = sum(q for _, q in (*book.bids, *book.asks))
        spread = 20 if book.mid is None else book.asks[0][0] - book.bids[0][0]
        return [
            depth / max(self.frozen_depth, 1),
            spread / max(self.frozen_spread, 1),
            volatility,
            max(0, now - self.started) / 1e9,
        ]

    def observe(self, book: Snapshot, now: int, volatility: float) -> None:
        if book.timestamp <= self.last_exchange:
            return
        self.last_exchange = book.timestamp
        # All episode decisions use the book that has already arrived.
        depth = sum(q for _, q in (*book.bids, *book.asks))
        spread = 20 if book.mid is None else book.asks[0][0] - book.bids[0][0]
        if self.depth == 0:
            self.depth = max(depth, 1)
        recovered = False
        if self.active:
            self.stable = (
                self.stable + 1
                if depth >= 0.8 * self.frozen_depth and spread <= 1.2 * self.frozen_spread
                else 0
            )
            recovered = self.stable >= 3
            if self.previous is not None and now > self.last_time:
                self.rows.append(
                    {
                        "features": self.previous,
                        "duration": (now - self.last_time) / 1e9,
                        "event": int(recovered),
                        "available": now,
                    }
                )
            if recovered:
                self.active = False
                self.recoveries += 1
        elif depth < 0.55 * self.depth or spread > 2 * self.spread:
            self.active, self.started, self.stable = True, now, 0
            self.frozen_depth, self.frozen_spread = self.depth, self.spread
            self.shocks += 1
        self.depth = 0.98 * self.depth + 0.02 * depth
        self.spread = 0.98 * self.spread + 0.02 * spread
        self.previous = self.features(book, now, volatility) if self.active else None
        self.last_time = now

    def finish(self, now: int) -> None:
        if self.active and self.previous is not None and now > self.last_time:
            self.rows.append(
                {
                    "features": self.previous,
                    "duration": (now - self.last_time) / 1e9,
                    "event": 0,
                    "available": now,
                }
            )
            self.last_time = now


@dataclass
class ResearchControls:
    exit_model: ExitRiskModel | None = None
    recovery_model: RecoveryModel | None = None
    capacity: CapacitySolution | None = None
    recovery_mode: str = "none"
    exit_failure_limit: float = 0.35
    exit_loss_budget: float = 25
    exit_horizon: float = 0.1

    def record(self) -> dict[str, Any]:
        return {
            "exit_model": None if self.exit_model is None else self.exit_model.record(),
            "recovery_model": None if self.recovery_model is None else self.recovery_model.record(),
            "capacity_model": None
            if self.capacity is None
            else {
                "limit": self.capacity.limit,
                "capacity": self.capacity.capacity,
                "steps": len(self.capacity.actions),
                "spread": self.capacity.spread,
                "hedge_cost": self.capacity.hedge_cost,
                "risk": self.capacity.risk,
                "terminal_cost": self.capacity.terminal_cost,
            },
            "recovery_mode": self.recovery_mode,
            "exit_failure_limit": self.exit_failure_limit,
            "exit_loss_budget": self.exit_loss_budget,
            "exit_horizon": self.exit_horizon,
        }

    @classmethod
    def restore(cls, record: dict[str, Any]) -> "ResearchControls":
        return cls(
            capacity=None
            if record.get("capacity_model") is None
            else solve_capacity(**record["capacity_model"]),
            exit_model=None
            if record["exit_model"] is None
            else ExitRiskModel.restore(record["exit_model"]),
            recovery_model=None
            if record["recovery_model"] is None
            else RecoveryModel.restore(record["recovery_model"]),
            recovery_mode=record["recovery_mode"],
            exit_failure_limit=record["exit_failure_limit"],
            exit_loss_budget=record["exit_loss_budget"],
            exit_horizon=record["exit_horizon"],
        )

    def restrict(self, sim: "Simulation", symbol: str, sizes: tuple[int, int]) -> tuple[int, int]:
        output = list(sizes)
        if self.exit_model is not None:
            for i, side in enumerate([1, -1]):
                while output[i] > 0:
                    low, high = sim.risk.extremes(symbol)
                    position = high + output[i] if side == 1 else low - output[i]
                    if abs(position) <= max(abs(low), abs(high)):
                        break
                    estimate = self.exit_model.predict(
                        exit_features(sim, symbol, position),
                        self.exit_horizon,
                        neighbours=min(30, max(12, len(self.exit_model.duration) // 3)),
                    )
                    if (
                        estimate.failure_upper <= self.exit_failure_limit
                        and estimate.loss_es <= self.exit_loss_budget
                    ):
                        break
                    output[i] -= 1
                    sim.research_rejections += 1
        tracker = sim.recovery[symbol]
        book = sim.features[symbol].last
        if tracker.active and book is not None:
            if self.recovery_mode == "cooldown":
                multiplier = float(sim.now - tracker.started >= 20_000_000)
            elif self.recovery_mode == "learned" and self.recovery_model is not None:
                x = tracker.features(book, sim.now, np.sqrt(sim.features[symbol].variance_rate))
                multiplier = float(self.recovery_model.probability([x], 0.02)[0])
                multiplier = 0 if multiplier < 0.5 else multiplier
            else:
                multiplier = 1.0
            output = [
                0 if multiplier == 0 else min(v, max(1, int(np.floor(v * multiplier))))
                for v in output
            ]
        return output[0], output[1]
