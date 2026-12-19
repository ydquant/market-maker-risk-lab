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

from mmrl.accounting import CashLedger, FuturesAccount
from mmrl.control import OptimalQuoter, choose_hedge, keep_order_value
from mmrl.core import Instrument, Order, OrderReport, Side, Snapshot, Status
from mmrl.evaluation import maximum_drawdown
from mmrl.exchange import Exchange
from mmrl.forecasting import CausalFeatures
from mmrl.markets import generate_path
from mmrl.models import avellaneda_stoikov, inventory_hjb
from mmrl.portfolio import PortfolioAction, allocate_actions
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
    feed_delay: float = 2
    order_delay: float = 2
    cancel_delay: float = 2
    report_delay: float = 2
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
    market_family: str = "simple"
    coupled_stress: bool = True
    variable_latency: bool = False
    accounting: str = "cash"
    tick_cents: int = 1
    margin_per_unit: int = 1000
    hedge_ratio: float | None = None
    risk_aversion: float = 0.03
    scenario_allocation: bool = False
    maintenance_fraction: float = 0.75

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
        if type(self.seed) is not int or self.seed < 0:
            raise ValueError("Seeds must be nonnegative integers.")
        if any(
            type(x) not in (int, float) or not np.isfinite(x) or x < 0
            for x in [self.feed_delay, self.order_delay, self.cancel_delay, self.report_delay]
        ):
            raise ValueError("Delays must be finite nonnegative milliseconds.")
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
            "probe",
            "adaptive",
            "optimal",
            "latency_optimal",
            "robust_optimal",
            "queue_optimal",
            "hjb",
        }:
            raise ValueError("Unknown quoting policy.")
        if not self.symbols or len(set(self.symbols)) != len(self.symbols) or len(self.symbols) > 8:
            raise ValueError("Choose one to eight distinct instrument names.")
        if self.hedge and len(self.symbols) != 2:
            raise ValueError("Hedging requires a second instrument.")
        if not all(math.isfinite(x) for x in [self.correlation, self.volatility, self.drift]):
            raise ValueError("Market parameters must be finite.")
        if not -1 <= self.correlation <= 1 or self.volatility < 0:
            raise ValueError("Invalid correlation or volatility.")
        if any(type(x) is not int for x in [self.maker_fee_cents, self.taker_fee_cents]):
            raise ValueError("Fees must be integer cents.")
        if self.market_family not in {
            "simple",
            "clustered",
            "jump",
            "thin",
        } or self.accounting not in {"cash", "futures"}:
            raise ValueError("Unknown market family or accounting convention.")
        if self.tick_cents < 1 or self.margin_per_unit < 0 or self.risk_aversion < 0:
            raise ValueError("Invalid tick, margin or risk parameters.")
        if (
            type(self.tick_cents) is not int
            or type(self.margin_per_unit) is not int
            or not np.isfinite(self.risk_aversion)
            or (self.hedge_ratio is not None and not np.isfinite(self.hedge_ratio))
        ):
            raise ValueError("Tick, margin and model parameters have invalid units or values.")
        if len(self.symbols) > 1 and self.correlation < -1 / (len(self.symbols) - 1):
            raise ValueError("The equicorrelation matrix is not positive semidefinite.")
        if not 0 <= self.maintenance_fraction <= 1:
            raise ValueError("Maintenance margin fraction must lie in [0,1].")


@dataclass
class LocalOrder:
    reservation: Reservation
    sent: int
    pending_new: bool = True
    pending_cancel: bool = False
    ahead: int = 0
    cancel_sent: int | None = None


@dataclass
class Result:
    config: Config
    metrics: dict[str, float | int]
    equity: list[dict[str, Any]]
    orders: list[dict[str, Any]]
    fills: list[dict[str, Any]]
    audit: list[dict[str, Any]]
    models: dict[str, Any] = field(default_factory=dict)


@dataclass(order=True)
class Event:
    time: int
    priority: int
    sequence: int
    kind: str = field(compare=False)
    payload: Any = field(compare=False)


class Simulation:
    def __init__(self, config: Config, quoter: OptimalQuoter | None = None) -> None:
        self.config = config
        instruments = [Instrument(symbol, config.tick_cents) for symbol in config.symbols]
        self.exchange = Exchange(instruments)
        definitions = {i.symbol: i for i in instruments}
        # Borrowing is allowed only in this synthetic experiment, at zero borrow cost.
        self.ledger: CashLedger | FuturesAccount = (
            FuturesAccount(Fraction(config.capital_cents), definitions)
            if config.accounting == "futures"
            else CashLedger(config.capital_cents, definitions, allow_short=True)
        )
        self.local_ledger: CashLedger | FuturesAccount = (
            FuturesAccount(Fraction(config.capital_cents), definitions)
            if config.accounting == "futures"
            else CashLedger(config.capital_cents, definitions, allow_short=True)
        )
        self.risk = RiskBook(
            self.local_ledger,
            config.inventory_limit,
            config.gross_limit_cents,
            max(config.maker_fee_cents, config.taker_fee_cents),
        )
        if config.accounting == "futures":
            self.risk.margin_per_unit = config.margin_per_unit
        self.quoter = quoter or OptimalQuoter(
            risk_aversion=config.risk_aversion,
            adaptive=config.policy == "adaptive",
            latency_aware=config.policy == "latency_optimal",
            uncertainty_weight=1.0 if config.policy == "robust_optimal" else 0.0,
        )
        self.features = {s: CausalFeatures() for s in config.symbols}
        self.order_features: dict[str, list[float]] = {}
        self.mark_history: list[tuple[int, str, float]] = []
        self.trade_volume = {s: 0.0 for s in config.symbols}
        self.path = (
            None
            if config.market_family == "simple"
            else generate_path(
                config.seed + 10_000,
                config.steps,
                len(config.symbols),
                config.correlation,
                config.market_family,
                config.coupled_stress,
            )
        )
        self.latency_rng = np.random.default_rng(config.seed + 20_000)
        self.action_rng = np.random.default_rng(config.seed + 30_000)
        self.last_report_delivery = 0
        self.estimated_cancel_delay = config.cancel_delay / 1000
        self.next_refresh = {s: 0 for s in config.symbols}
        self.allocation_sizes = {s: config.order_size for s in config.symbols}
        self.hjb = (
            inventory_hjb(
                config.inventory_limit,
                config.steps,
                config.steps / 1000,
                [0.0, 1.0, 2.0, 3.0, 4.0],
                arrival=20,
                penalty=config.risk_aversion,
                fee=config.maker_fee_cents / config.tick_cents,
                allow_withdrawal=True,
            )
            if config.policy == "hjb"
            else None
        )
        self.observed: dict[str, Snapshot] = {}
        self.observed_marks: dict[str, Fraction] = {}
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
        if type(time) is not int or time < self.now:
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
                self.holding_pnl += (
                    self.ledger.positions.get(symbol, 0)
                    * (mark - self.last_marks[symbol])
                    * self.config.tick_cents
                )
        self.last_marks.update(marks)

    def deliver_book(self, symbol: str) -> None:
        self.schedule(
            self.now + self.delay(self.config.feed_delay), 1, "feed", self.exchange.snapshot(symbol)
        )

    def delay(self, base: float) -> int:
        factor = 1.0
        if self.config.variable_latency and self.path is not None:
            factor = float(self.path.delay[min(self.now // STEP_NS, self.config.steps - 1)])
            factor *= float(self.latency_rng.lognormal(-0.02, 0.2))
        return int(round(base * STEP_NS * factor))

    def own_report(self, kind: str, payload: Any) -> None:
        # A reliable own-order stream preserves exchange report order despite transport jitter.
        delivery = max(self.now + self.delay(self.config.report_delay), self.last_report_delivery)
        self.last_report_delivery = delivery
        self.schedule(delivery, 2, kind, payload)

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
            self.own_report("report", payload)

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
            if fill.maker:
                self.schedule(
                    self.now + self.delay(self.config.feed_delay),
                    1,
                    "trade",
                    (fill.symbol, int(fill.side), fill.price, fill.quantity, self.now),
                )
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
                self.execution_edge += (
                    fill.side * fill.quantity * (mark - fill.price) * self.config.tick_cents
                )
                row = asdict(fill)
                row["fee_cents"] = fee
                row["pre_mid"] = float(mark)
                row["features"] = self.order_features.get(fill.order_id)
                self.fill_log.append(row)
                self.own_report("fill", (fill, fee))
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
        reason = self.risk.reserve(oid, reservation, self.observed_marks)
        if reason:
            self.rejections[reason] += 1
            return False
        snap = self.observed.get(symbol)
        ahead = (
            0
            if snap is None
            else sum(q for p, q in (snap.bids if side == Side.BUY else snap.asks) if p == price)
        )
        self.local_orders[oid] = LocalOrder(reservation, self.now, ahead=ahead)
        feature_state = self.features[symbol]
        if feature_state.last is not None and feature_state.last.mid is not None:
            self.order_features[oid] = feature_state.vector(
                int(side), int(side) * (float(feature_state.last.mid) - price), ahead, self.now
            ).tolist()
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
                "features": self.order_features.get(oid),
            }
        )
        self.schedule(
            self.now + self.delay(self.config.order_delay),
            0,
            "new",
            (oid, "mm", symbol, side, price, quantity, not aggressive, aggressive),
        )
        return True

    def cancel_local(self, oid: str) -> None:
        local = self.local_orders[oid]
        if not local.pending_new and not local.pending_cancel:
            local.pending_cancel = True
            local.cancel_sent = self.now
            self.order_log.append({"time": self.now, "order_id": oid, "action": "cancel"})
            self.schedule(self.now + self.delay(self.config.cancel_delay), 0, "cancel", oid)

    def world(self, step: int) -> None:
        c = self.config
        stressed = c.stress and c.steps // 3 <= step < c.steps // 2
        shock = self.price_rng.normal(size=len(c.symbols))
        if self.path is not None:
            shock = self.path.innovations[step]
        elif len(c.symbols) == 2:
            shock[1] = c.correlation * shock[0] + math.sqrt(1 - c.correlation**2) * shock[1]
        elif len(c.symbols) > 2:
            matrix = np.full((len(c.symbols), len(c.symbols)), c.correlation)
            np.fill_diagonal(matrix, 1)
            vals, vectors = np.linalg.eigh(matrix)
            shock = vectors @ (np.sqrt(np.maximum(vals, 0)) * shock)
        self.fundamental += c.drift + c.volatility * shock * (3 if stressed else 1)
        self.fundamental = np.maximum(100, self.fundamental)
        if step % 10 == 0 or self.path is not None:
            for symbol, fundamental in zip(c.symbols, self.fundamental, strict=True):
                if self.path is not None:
                    if step < self.next_refresh[symbol]:
                        continue
                    self.next_refresh[symbol] = step + int(self.depth_rng.geometric(0.1))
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
                        if self.path is not None:
                            size = max(1, round(size * float(self.path.depth[step])))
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
            if self.path is not None:
                buy_probability = float(
                    np.clip(buy_probability + 0.2 * self.path.flow_bias[step], 0.01, 0.99)
                )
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
        self.mark_history.extend((self.now, s, float(m)) for s, m in marks.items())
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
        if c.policy in {
            "adaptive",
            "optimal",
            "latency_optimal",
            "robust_optimal",
            "queue_optimal",
        }:
            decision = self.quoter.choose(
                self.features[symbol],
                self.now,
                float(self.local_ledger.positions.get(symbol, 0)),
                c.inventory_limit,
                c.order_size,
                c.maker_fee_cents / c.tick_cents,
                self.estimated_cancel_delay,
                risk_inventory=(
                    float(self.local_ledger.positions.get(symbol, 0))
                    + c.correlation
                    * sum(q for s, q in self.local_ledger.positions.items() if s != symbol)
                    if c.coordinated
                    else None
                ),
            )
            self.risk.symbol_limits[symbol] = decision.soft_limit
            return decision.bid, decision.ask, decision.bid_size, decision.ask_size
        if self.hjb is not None:
            t = min(c.steps - 1, self.now // STEP_NS)
            q_index = self.local_ledger.positions.get(symbol, 0) + c.inventory_limit
            bd, ad = self.hjb.bid_distance[t, q_index], self.hjb.ask_distance[t, q_index]
            return (
                int(np.floor(float(snap.mid) - bd)) if np.isfinite(bd) else snap.bids[0][0],
                int(np.ceil(float(snap.mid) + ad)) if np.isfinite(ad) else snap.asks[0][0],
                int(np.isfinite(bd)),
                int(np.isfinite(ad)),
            )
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
        if c.policy == "probe":
            half = float(self.action_rng.integers(0, 5))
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
        if self.margin_guard():
            return
        if c.scenario_allocation and self.now % (50 * STEP_NS) == 0:
            self.coordinate()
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
                if c.scenario_allocation:
                    buy_size, sell_size = (
                        min(buy_size, self.allocation_sizes[symbol]),
                        min(sell_size, self.allocation_sizes[symbol]),
                    )
                price, size = (bid, buy_size) if side == Side.BUY else (ask, sell_size)
                if size == 0:
                    for oid, _ in existing:
                        self.cancel_local(oid)
                    continue
                if existing:
                    for oid, order in existing:
                        threshold = 2 if c.policy == "queue" else 0
                        change = abs(order.reservation.price - price) > threshold
                        if c.policy == "probe":
                            change = self.now - order.sent >= 20 * STEP_NS
                        if c.policy == "queue_optimal" and change:
                            queue_snap = self.observed[symbol]
                            mid = float(queue_snap.mid or order.reservation.price)
                            rate = max(100.0, self.trade_volume[symbol] * 50)
                            keep = keep_order_value(
                                order.ahead,
                                order.reservation.remaining,
                                rate,
                                0.02,
                                int(side) * (mid - order.reservation.price)
                                - c.maker_fee_cents / c.tick_cents,
                                0,
                                1.0,
                                c.cancel_delay / 1000,
                            )
                            depth = sum(
                                q
                                for p, q in (
                                    queue_snap.bids if side == Side.BUY else queue_snap.asks
                                )
                                if p == price
                            )
                            replace_value = keep_order_value(
                                depth,
                                size,
                                rate,
                                0.02,
                                int(side) * (mid - price) - c.maker_fee_cents / c.tick_cents,
                                0,
                                1.0,
                                c.cancel_delay / 1000,
                            )
                            change = replace_value > keep
                        if change or size < order.reservation.remaining:
                            self.cancel_local(oid)
                else:
                    self.send(symbol, side, price, size)
        if c.hedge:
            symbol = c.symbols[1]
            pending = any(o.reservation.symbol == symbol for o in self.local_orders.values())
            ratio = c.correlation if c.hedge_ratio is None else c.hedge_ratio
            target = round(-ratio * self.local_ledger.positions.get(c.symbols[0], 0))
            delta = target - self.local_ledger.positions.get(symbol, 0)
            if c.hedge_ratio is not None:
                variance = max(self.features[symbol].variance_rate, 1)
                delta = choose_hedge(
                    self.local_ledger.positions.get(c.symbols[0], 0),
                    self.local_ledger.positions.get(symbol, 0),
                    ratio * variance,
                    variance,
                    1 + c.taker_fee_cents / c.tick_cents,
                    c.risk_aversion * 0.02,
                    c.order_size,
                )
            snap = self.observed.get(symbol)
            if (
                not pending
                and abs(delta) >= (1 if c.hedge_ratio is not None else 2)
                and snap
                and snap.mid is not None
            ):
                side = Side.BUY if delta > 0 else Side.SELL
                price = snap.asks[0][0] + 10 if side == Side.BUY else max(1, snap.bids[0][0] - 10)
                self.send(symbol, side, price, min(abs(delta), c.order_size), aggressive=True)

    def margin_guard(self) -> bool:
        if not isinstance(self.local_ledger, FuturesAccount):
            return False
        required = (
            sum(abs(q) for q in self.local_ledger.positions.values())
            * self.config.margin_per_unit
            * self.config.maintenance_fraction
        )
        if self.local_ledger.equity(self.observed_marks) >= required:
            return False
        self.audit.append({"time": self.now, "kind": "margin_call"})
        self.stop()
        return True

    def coordinate(self) -> None:
        c = self.config
        if any(s not in self.observed_marks for s in c.symbols):
            return
        n = len(c.symbols)
        unit = np.array([float(self.observed_marks[s]) * c.tick_cents for s in c.symbols])
        current = np.array([self.local_ledger.positions.get(s, 0) for s in c.symbols]) * unit
        lower = np.array([self.risk.extremes(s)[0] for s in c.symbols]) * unit
        upper = np.array([self.risk.extremes(s)[1] for s in c.symbols]) * unit
        menus = []
        shocks = np.linspace(-2, 2, 9)
        for i, symbol in enumerate(c.symbols):
            menu = []
            volatility = np.sqrt(max(self.features[symbol].variance_rate, 1) * 0.02) * c.tick_cents
            for size in range(c.order_size + 1):
                buys, sells = np.zeros(n), np.zeros(n)
                active_buys = sum(
                    o.remaining
                    for o in self.risk.pending.values()
                    if o.symbol == symbol and o.side == Side.BUY
                )
                active_sells = sum(
                    o.remaining
                    for o in self.risk.pending.values()
                    if o.symbol == symbol and o.side == Side.SELL
                )
                buys[i], sells[i] = (
                    max(0, size - active_buys) * unit[i],
                    max(0, size - active_sells) * unit[i],
                )
                pnl = (
                    self.local_ledger.positions.get(symbol, 0) * volatility * shocks
                    + size * (2 * c.tick_cents - volatility * abs(shocks)) * 0.2
                )
                position = self.local_ledger.positions.get(symbol, 0)
                prior = max(abs(position - active_sells), abs(position + active_buys))
                proposed = max(
                    abs(position - max(size, active_sells)), abs(position + max(size, active_buys))
                )
                margin = (
                    (proposed - prior) * c.margin_per_unit
                    if c.accounting == "futures"
                    else max(0, size - active_buys) * unit[i]
                )
                menu.append(
                    PortfolioAction(
                        f"{symbol}:{size}", np.zeros(n), pnl, float(margin), 0, buys, sells
                    )
                )
            menus.append(menu)
        factors = np.ones((n, 1))
        self.risk.factor_loadings, self.risk.factor_limits = (
            factors,
            np.array([float(c.gross_limit_cents)]),
        )
        if c.accounting == "futures":
            reserved = np.maximum(abs(lower / unit), abs(upper / unit)).sum() * c.margin_per_unit
            available = float(self.local_ledger.equity(self.observed_marks)) - reserved
        else:
            reserved = sum(
                o.price * o.remaining * c.tick_cents
                for o in self.risk.pending.values()
                if o.side == Side.BUY
            )
            available = float(self.local_ledger.cash) - reserved
        try:
            allocation = allocate_actions(
                menus,
                current,
                upper - current,
                current - lower,
                factors,
                [c.gross_limit_cents],
                c.gross_limit_cents,
                max(0, available),
                c.inventory_limit,
                es_weight=0.1,
            )
            self.allocation_sizes = {
                s: int(name.rsplit(":", 1)[1])
                for s, name in zip(c.symbols, allocation.names, strict=True)
            }
            self.audit.append(
                {
                    "time": self.now,
                    "kind": "allocation",
                    "sizes": self.allocation_sizes.copy(),
                    "value": allocation.value,
                }
            )
        except ValueError:
            self.allocation_sizes = {s: 0 for s in c.symbols}
            self.audit.append({"time": self.now, "kind": "allocation_blocked"})

    def stop(self) -> None:
        self.trading = False
        for oid in list(self.local_orders):
            self.cancel_local(oid)
        # Wait for final arrivals/cancellations before sending executable exits.
        delay = self.config.order_delay + self.config.cancel_delay + self.config.report_delay + 2
        self.schedule(self.now + int(round(delay * STEP_NS)), 3, "flatten")

    def flatten(self) -> None:
        if self.local_orders:
            for oid in list(self.local_orders):
                self.cancel_local(oid)
            self.schedule(
                self.now
                + int(round((self.config.report_delay + self.config.cancel_delay + 1) * STEP_NS)),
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
                o.price * o.remaining * c.tick_cents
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
                if self.features[payload.symbol].update(payload, self.now):
                    self.observed[payload.symbol] = payload
                    if payload.mid is not None:
                        self.observed_marks[payload.symbol] = payload.mid
                    self.audit[-1]["book"] = {
                        "symbol": payload.symbol,
                        "bids": payload.bids,
                        "asks": payload.asks,
                    }
            elif kind == "trade":
                symbol, passive_side, price, quantity, source_time = payload
                if source_time > self.now:
                    raise AssertionError("Future trade delivered.")
                self.trade_volume[symbol] = 0.95 * self.trade_volume[symbol] + quantity
                for order in self.local_orders.values():
                    r = order.reservation
                    if r.symbol == symbol and int(r.side) == passive_side and r.price == price:
                        order.ahead = max(0, order.ahead - quantity)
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
                    if terminal and local.cancel_sent is not None:
                        elapsed = (self.now - local.cancel_sent) / 1e9
                        self.estimated_cancel_delay = (
                            0.9 * self.estimated_cancel_delay + 0.1 * elapsed
                        )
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
            "margin_calls": sum(r["kind"] == "margin_call" for r in self.audit),
        }
        models = {
            "forecasts": None if self.quoter.forecasts is None else self.quoter.forecasts.record(),
            "quoter": {
                "horizon": self.quoter.horizon,
                "risk_aversion": self.quoter.risk_aversion,
                "adaptive": self.quoter.adaptive,
                "latency_aware": self.quoter.latency_aware,
                "uncertainty_weight": self.quoter.uncertainty_weight,
                "typed_uncertainty": self.quoter.typed_uncertainty,
                "inventory_budget": self.quoter.inventory_budget,
                "max_distance": self.quoter.max_distance,
            },
        }
        return Result(
            c, metrics, self.equity_log, self.order_log, self.fill_log, self.audit, models
        )
