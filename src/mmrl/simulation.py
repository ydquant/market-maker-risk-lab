"""A causal synthetic exchange run, with separate exchange and strategy accounts.

Background liquidity is exogenous and replenished. It is useful for execution
tests, but it does not represent a calibrated population of competing firms.
"""

import heapq
import math
from collections import Counter
from dataclasses import asdict, dataclass, field
from fractions import Fraction
from typing import Any

import numpy as np

from mmrl.accounting import CashLedger
from mmrl.core import Instrument, Order, OrderReport, Side, Snapshot, Status
from mmrl.evaluation import maximum_drawdown
from mmrl.exchange import Exchange
from mmrl.models import avellaneda_stoikov
from mmrl.risk import Reservation, RiskBook

STEP_NS = 1_000_000


@dataclass(frozen=True)
class Config:
    seed: int = 42
    steps: int = 1000
    policy: str = "inventory"
    symbols: tuple[str, ...] = ("A",)
    capital_cents: int = 1_000_000
    inventory_limit: int = 12
    gross_limit_cents: int = 200_000
    order_size: int = 2
    feed_delay: int = 2
    order_delay: int = 2
    cancel_delay: int = 2
    report_delay: int = 2
    quote_interval: int = 10
    maker_fee_cents: int = 0
    taker_fee_cents: int = 1
    correlation: float = 0.8
    volatility: float = 0.7
    drift: float = 0.0
    stress: bool = False
    coordinated: bool = False
    hedge: bool = False
    quote_secondary: bool = True

    def __post_init__(self) -> None:
        integer_fields = [
            self.steps,
            self.capital_cents,
            self.inventory_limit,
            self.gross_limit_cents,
            self.order_size,
            self.quote_interval,
        ]
        if any(type(x) is not int or x < 1 for x in integer_fields):
            raise ValueError("Run size, capital, limits, order size and interval must be positive.")
        if any(
            type(x) is not int or x < 0
            for x in [
                self.seed,
                self.feed_delay,
                self.order_delay,
                self.cancel_delay,
                self.report_delay,
            ]
        ):
            raise ValueError("Seeds and delays must be nonnegative integers.")
        if self.policy not in {
            "none",
            "fixed",
            "linear",
            "inventory",
            "as",
            "adverse",
            "latency",
            "robust",
            "queue",
        }:
            raise ValueError("Unknown quoting policy.")
        if not self.symbols or len(set(self.symbols)) != len(self.symbols) or len(self.symbols) > 2:
            raise ValueError("Choose one or two distinct instrument names.")
        if self.hedge and len(self.symbols) != 2:
            raise ValueError("Hedging requires a second instrument.")
        if not all(math.isfinite(x) for x in [self.correlation, self.volatility, self.drift]):
            raise ValueError("Market parameters must be finite.")
        if not -1 <= self.correlation <= 1 or self.volatility < 0:
            raise ValueError("Invalid correlation or volatility.")
        if any(type(x) is not int for x in [self.maker_fee_cents, self.taker_fee_cents]):
            raise ValueError("Fees must be integer cents.")


@dataclass
class LocalOrder:
    reservation: Reservation
    sent: int
    pending_new: bool = True
    pending_cancel: bool = False


@dataclass
class Result:
    config: Config
    metrics: dict[str, float | int]
    equity: list[dict[str, Any]]
    orders: list[dict[str, Any]]
    fills: list[dict[str, Any]]
    audit: list[dict[str, Any]]


@dataclass(order=True)
class Event:
    time: int
    priority: int
    sequence: int
    kind: str = field(compare=False)
    payload: Any = field(compare=False)


class Simulation:
    def __init__(self, config: Config) -> None:
        self.config = config
        instruments = [Instrument(symbol) for symbol in config.symbols]
        self.exchange = Exchange(instruments)
        definitions = {i.symbol: i for i in instruments}
        # Borrowing is allowed only in this synthetic experiment, at zero borrow cost.
        self.ledger = CashLedger(config.capital_cents, definitions, allow_short=True)
        self.local_ledger = CashLedger(config.capital_cents, definitions, allow_short=True)
        self.risk = RiskBook(
            self.local_ledger,
            config.inventory_limit,
            config.gross_limit_cents,
            max(config.maker_fee_cents, config.taker_fee_cents),
        )
        self.observed: dict[str, Snapshot] = {}
        self.local_orders: dict[str, LocalOrder] = {}
        self.events: list[Event] = []
        self.audit: list[dict[str, Any]] = []
        self.order_log: list[dict[str, Any]] = []
        self.fill_log: list[dict[str, Any]] = []
        self.equity_log: list[dict[str, Any]] = []
        self.rejections: Counter[str] = Counter()
        self._event_sequence = 0
        self._order_sequence = 0
        self.now = 0
        self.trading = True
        self.hedge_pending = False
        self.exit_attempts = 0
        self.peak_inventory = 0
        self.inventory_seconds = 0.0
        self.quoted_notional_seconds = 0.0
        self.holding_pnl = Fraction(0)
        self.execution_edge = Fraction(0)
        self.last_marks: dict[str, Fraction] = {}
        self.fundamental = np.full(len(config.symbols), 10_000.0)
        seeds = np.random.SeedSequence(config.seed).spawn(3)
        self.price_rng, self.flow_rng, self.depth_rng = [np.random.default_rng(s) for s in seeds]

    def schedule(self, time: int, priority: int, kind: str, payload: Any = None) -> None:
        if time < self.now:
            raise ValueError("An event cannot be scheduled into the past.")
        self._event_sequence += 1
        heapq.heappush(self.events, Event(time, priority, self._event_sequence, kind, payload))

    def marks(self) -> dict[str, Fraction]:
        marks = dict(self.last_marks)
        for symbol in self.config.symbols:
            mid = self.exchange.snapshot(symbol).mid
            if mid is not None:
                marks[symbol] = mid
        return marks

    def record_mark_change(self) -> None:
        marks = self.marks()
        for symbol, mark in marks.items():
            if symbol in self.last_marks:
                self.holding_pnl += self.ledger.positions.get(symbol, 0) * (
                    mark - self.last_marks[symbol]
                )
        self.last_marks.update(marks)

    def deliver_book(self, symbol: str) -> None:
        self.schedule(
            self.now + self.config.feed_delay * STEP_NS, 1, "feed", self.exchange.snapshot(symbol)
        )

    def report(self, order: Order) -> None:
        if order.owner == "mm":
            payload = OrderReport(
                order.order_id,
                order.symbol,
                order.side,
                order.price,
                order.remaining,
                order.status,
                self.now,
            )
            self.schedule(self.now + self.config.report_delay * STEP_NS, 2, "report", payload)

    def submit_exchange(self, payload: tuple[Any, ...]) -> None:
        oid, owner, symbol, side, price, quantity, post_only, ioc = payload
        self.record_mark_change()
        order, fills = self.exchange.submit(
            oid, owner, symbol, side, price, quantity, self.now, post_only=post_only, ioc=ioc
        )
        touched = {oid}
        # The old mark is our declared mark for every fill in this matching event.
        mark = self.last_marks.get(symbol, Fraction(price))
        for fill in fills:
            touched.add(fill.order_id)
            if fill.owner == "mm":
                fee_rate = (
                    self.config.maker_fee_cents if fill.maker else self.config.taker_fee_cents
                )
                fee = fee_rate * fill.quantity
                self.ledger.apply(fill, fee)
                self.peak_inventory = max(
                    self.peak_inventory, abs(self.ledger.positions.get(fill.symbol, 0))
                )
                if self.peak_inventory > self.config.inventory_limit:
                    raise AssertionError("A fill exceeded reserved inventory capacity.")
                self.execution_edge += fill.side * fill.quantity * (mark - fill.price)
                row = asdict(fill)
                row["fee_cents"] = fee
                self.fill_log.append(row)
                self.schedule(self.now + self.config.report_delay * STEP_NS, 2, "fill", (fill, fee))
        for key in sorted(touched):
            self.report(self.exchange.orders[key])
        self.record_mark_change()
        self.deliver_book(symbol)

    def cancel_exchange(self, order_id: str) -> None:
        self.record_mark_change()
        self.exchange.cancel(order_id, self.now)
        order = self.exchange.orders[order_id]
        self.report(order)
        self.record_mark_change()
        self.deliver_book(order.symbol)

    def send(
        self, symbol: str, side: Side, price: int, quantity: int, *, aggressive: bool = False
    ) -> bool:
        self._order_sequence += 1
        oid = f"mm-{self._order_sequence}"
        reservation = Reservation(symbol, side, price, quantity)
        observed_marks = {s: snap.mid for s, snap in self.observed.items() if snap.mid is not None}
        reason = self.risk.reserve(oid, reservation, observed_marks)
        if reason:
            self.rejections[reason] += 1
            return False
        self.local_orders[oid] = LocalOrder(reservation, self.now)
        self.order_log.append(
            {
                "time": self.now,
                "order_id": oid,
                "action": "new",
                "symbol": symbol,
                "side": int(side),
                "price": price,
                "quantity": quantity,
                "aggressive": aggressive,
            }
        )
        self.schedule(
            self.now + self.config.order_delay * STEP_NS,
            0,
            "new",
            (oid, "mm", symbol, side, price, quantity, not aggressive, aggressive),
        )
        return True

    def cancel_local(self, oid: str) -> None:
        local = self.local_orders[oid]
        if not local.pending_new and not local.pending_cancel:
            local.pending_cancel = True
            self.order_log.append({"time": self.now, "order_id": oid, "action": "cancel"})
            self.schedule(self.now + self.config.cancel_delay * STEP_NS, 0, "cancel", oid)

    def world(self, step: int) -> None:
        c = self.config
        stressed = c.stress and c.steps // 3 <= step < c.steps // 2
        shock = self.price_rng.normal(size=len(c.symbols))
        if len(c.symbols) == 2:
            shock[1] = c.correlation * shock[0] + math.sqrt(1 - c.correlation**2) * shock[1]
        self.fundamental += c.drift + c.volatility * shock * (3 if stressed else 1)
        self.fundamental = np.maximum(100, self.fundamental)
        if step % 10 == 0:
            for symbol, fundamental in zip(c.symbols, self.fundamental, strict=True):
                for order in list(self.exchange.live(symbol)):
                    if order.owner == "background":
                        self.cancel_exchange(order.order_id)
                centre = round(float(fundamental))
                for side in [Side.BUY, Side.SELL]:
                    for level in range(1, 4):
                        size = (
                            int(self.depth_rng.integers(3, 10))
                            if stressed
                            else int(self.depth_rng.integers(8, 24))
                        )
                        oid = f"bg-{symbol}-{step}-{int(side)}-{level}"
                        self.submit_exchange(
                            (
                                oid,
                                "background",
                                symbol,
                                side,
                                centre - int(side) * level,
                                size,
                                False,
                                False,
                            )
                        )
        for symbol, fundamental in zip(c.symbols, self.fundamental, strict=True):
            snap = self.exchange.snapshot(symbol)
            if snap.mid is None or self.flow_rng.random() > (0.7 if stressed else 0.3):
                continue
            displacement = float(fundamental) - float(snap.mid)
            buy_probability = 1 / (1 + math.exp(-max(-20, min(20, displacement))))
            side = Side.BUY if self.flow_rng.random() < buy_probability else Side.SELL
            size = int(self.flow_rng.integers(1, 7 if stressed else 4))
            oid = f"taker-{symbol}-{step}"
            self.submit_exchange(
                (
                    oid,
                    "consumer",
                    symbol,
                    side,
                    1_000_000 if side == Side.BUY else 1,
                    size,
                    False,
                    True,
                )
            )
        self.record_mark_change()
        marks = self.marks()
        if all(s in marks for s, q in self.ledger.positions.items() if q):
            equity = self.ledger.equity(marks)
            self.equity_log.append(
                {
                    "time": self.now,
                    "equity_cents": float(equity),
                    "positions": dict(self.ledger.positions),
                }
            )

    def desired(self, symbol: str) -> tuple[int, int, int, int] | None:
        if self.config.policy == "none":
            return None
        snap = self.observed.get(symbol)
        if snap is None or snap.mid is None:
            return None
        c = self.config
        age = (self.now - snap.timestamp) / STEP_NS
        if c.policy == "latency" and age > 2 * c.quote_interval:
            return None
        q = float(self.local_ledger.positions.get(symbol, 0))
        if (c.coordinated or c.hedge) and len(c.symbols) == 2:
            other = c.symbols[1] if symbol == c.symbols[0] else c.symbols[0]
            q += c.correlation * self.local_ledger.positions.get(other, 0)
        mid, half = float(snap.mid), 2.0
        centre = mid if c.policy == "fixed" else mid - 0.3 * q
        if c.policy == "as":
            centre, spread = avellaneda_stoikov(mid, q, c.volatility**2 * 1000, 0.05, 0.02, 0.8)
            half = spread / 2
        if c.policy == "adverse":
            centre += 1.5 * snap.imbalance
        if c.policy == "robust":
            half += 2
        if c.policy == "latency":
            half += min(5, c.volatility * math.sqrt(age))
        bid_size = ask_size = c.order_size
        if c.policy == "inventory":
            bid_size = max(1, round(c.order_size * (1 - q / c.inventory_limit)))
            ask_size = max(1, round(c.order_size * (1 + q / c.inventory_limit)))
        return max(1, math.floor(centre - half)), math.ceil(centre + half), bid_size, ask_size

    def decision(self) -> None:
        c = self.config
        if not self.trading:
            return
        quoted_symbols = c.symbols[:1] if c.hedge or not c.quote_secondary else c.symbols
        for symbol in quoted_symbols:
            desired = self.desired(symbol)
            for side in [Side.BUY, Side.SELL]:
                existing = [
                    (oid, o)
                    for oid, o in self.local_orders.items()
                    if o.reservation.symbol == symbol and o.reservation.side == side
                ]
                if desired is None:
                    for oid, _ in existing:
                        self.cancel_local(oid)
                    continue
                bid, ask, buy_size, sell_size = desired
                price, size = (bid, buy_size) if side == Side.BUY else (ask, sell_size)
                if existing:
                    for oid, order in existing:
                        threshold = 2 if c.policy == "queue" else 0
                        if abs(order.reservation.price - price) > threshold:
                            self.cancel_local(oid)
                else:
                    self.send(symbol, side, price, size)
        if c.hedge:
            symbol = c.symbols[1]
            pending = any(o.reservation.symbol == symbol for o in self.local_orders.values())
            target = round(-c.correlation * self.local_ledger.positions.get(c.symbols[0], 0))
            delta = target - self.local_ledger.positions.get(symbol, 0)
            snap = self.observed.get(symbol)
            if not pending and abs(delta) >= 2 and snap and snap.mid is not None:
                side = Side.BUY if delta > 0 else Side.SELL
                price = snap.asks[0][0] + 10 if side == Side.BUY else max(1, snap.bids[0][0] - 10)
                self.send(symbol, side, price, min(abs(delta), c.order_size), aggressive=True)

    def stop(self) -> None:
        self.trading = False
        for oid in list(self.local_orders):
            self.cancel_local(oid)
        # Wait for final arrivals/cancellations before sending executable exits.
        delay = self.config.order_delay + self.config.cancel_delay + self.config.report_delay + 2
        self.schedule(self.now + delay * STEP_NS, 3, "flatten")

    def flatten(self) -> None:
        if self.local_orders:
            for oid in list(self.local_orders):
                self.cancel_local(oid)
            self.schedule(
                self.now + (self.config.report_delay + self.config.cancel_delay + 1) * STEP_NS,
                3,
                "flatten",
            )
            return
        for symbol, position in list(self.local_ledger.positions.items()):
            if position:
                self.exit_attempts += 1
                side = Side.SELL if position > 0 else Side.BUY
                snap = self.observed.get(symbol)
                levels = () if snap is None else (snap.bids if side == Side.SELL else snap.asks)
                if levels:
                    price = max(1, levels[-1][0] - 10) if side == Side.SELL else levels[-1][0] + 10
                    self.send(symbol, side, price, abs(position), aggressive=True)

    def run(self) -> Result:
        c = self.config
        for step in range(c.steps):
            self.schedule(step * STEP_NS, 0, "world", step)
            if step % c.quote_interval == 0:
                self.schedule(step * STEP_NS, 3, "decision")
        self.schedule(c.steps * STEP_NS, 3, "stop")
        while self.events:
            event = heapq.heappop(self.events)
            elapsed = (event.time - self.now) / 1e9
            self.inventory_seconds += elapsed * sum(abs(q) for q in self.ledger.positions.values())
            self.quoted_notional_seconds += elapsed * sum(
                o.price * o.remaining
                for s in c.symbols
                for o in self.exchange.live(s)
                if o.owner == "mm"
            )
            self.now = event.time
            kind, payload = event.kind, event.payload
            self.audit.append({"time": self.now, "kind": kind})
            if kind in {"feed", "report", "fill"}:
                source_time = (
                    payload.exchange_time
                    if kind == "report"
                    else payload[0].timestamp
                    if kind == "fill"
                    else payload.timestamp
                )
                self.audit[-1]["source_time"] = source_time
                if source_time > self.now:
                    raise AssertionError("Future information delivered to strategy.")
            if kind == "world":
                self.world(payload)
            elif kind == "feed":
                self.observed[payload.symbol] = payload
            elif kind == "new":
                self.submit_exchange(payload)
            elif kind == "cancel":
                self.cancel_exchange(payload)
            elif kind == "fill":
                self.local_ledger.apply(*payload)
            elif kind == "report":
                report: OrderReport = payload
                local = self.local_orders.get(report.order_id)
                if local is not None:
                    terminal = report.status != Status.LIVE
                    self.risk.reconcile(report.order_id, 0 if terminal else report.remaining)
                    if terminal:
                        del self.local_orders[report.order_id]
                    else:
                        local.pending_new = False
                        local.reservation = self.risk.pending[report.order_id]
                        if not self.trading:
                            self.cancel_local(report.order_id)
            elif kind == "decision":
                self.decision()
            elif kind == "stop":
                self.stop()
            elif kind == "flatten":
                self.flatten()
            else:
                raise AssertionError(f"Unhandled event: {kind}")
        self.record_mark_change()
        final = self.ledger.equity(self.marks())
        expected = c.capital_cents + self.holding_pnl + self.execution_edge - self.ledger.fees
        if final != expected:
            raise AssertionError(f"P&L attribution mismatch: {final} != {expected}")
        if (
            self.local_ledger.cash != self.ledger.cash
            or self.local_ledger.positions != self.ledger.positions
        ):
            raise AssertionError("Strategy and exchange accounts did not reconcile.")
        self.equity_log.append(
            {
                "time": self.now,
                "equity_cents": float(final),
                "positions": dict(self.ledger.positions),
            }
        )
        path = [float(c.capital_cents)] + [e["equity_cents"] for e in self.equity_log]
        metrics: dict[str, float | int] = {
            "net_pnl_cents": float(final - c.capital_cents),
            "holding_pnl_cents": float(self.holding_pnl),
            "execution_edge_cents": float(self.execution_edge),
            "fees_cents": self.ledger.fees,
            "maximum_drawdown_cents": maximum_drawdown(path),
            "peak_inventory": self.peak_inventory,
            "inventory_unit_seconds": self.inventory_seconds,
            "quoted_notional_cent_seconds": self.quoted_notional_seconds,
            "filled_units": sum(f["quantity"] for f in self.fill_log),
            "fills": len(self.fill_log),
            "messages": len(self.order_log),
            "risk_rejections": sum(self.rejections.values()),
            "residual_inventory": sum(abs(q) for q in self.ledger.positions.values()),
            "stale_final_marks": sum(
                self.exchange.snapshot(s).mid is None for s, q in self.ledger.positions.items() if q
            ),
        }
        return Result(c, metrics, self.equity_log, self.order_log, self.fill_log, self.audit)
