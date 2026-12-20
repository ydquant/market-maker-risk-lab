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
from mmrl.control import (
    OptimalQuoter,
    choose_hedge,
    joint_quote_hedge,
    keep_order_value,
    queue_risk_cost,
)
from mmrl.core import Fill, Instrument, Order, OrderReport, Side, Snapshot, Status
from mmrl.evaluation import maximum_drawdown
from mmrl.exchange import Exchange
from mmrl.forecasting import CausalFeatures, TradeIntensity
from mmrl.integrated import RecoveryTracker, ResearchControls, exit_features
from mmrl.markets import generate_path
from mmrl.microstructure import CostAccrual, DirectionSignal, FlowState, LinearImpact, QuoteBelief
from mmrl.models import avellaneda_stoikov, inventory_hjb
from mmrl.portfolio import PortfolioAction, allocate_actions
from mmrl.research import HedgeCapacity
from mmrl.research_models import solve_capacity
from mmrl.risk import Reservation, RiskBook

STEP_NS = 1_000_000


@dataclass(frozen=True)
class Config:
    seed: int = 42
    steps: int = 1000
    policy: str = "baseline"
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
    volatility: float = 0.15
    drift: float = 0.0
    stress: bool = False
    coordinated: bool = False
    hedge: bool = False
    quote_secondary: bool = True
    market_family: str = "clustered"
    coupled_stress: bool = True
    variable_latency: bool = False
    accounting: str = "cash"
    tick_cents: int = 1
    margin_per_unit: int = 1000
    hedge_ratio: float | None = None
    risk_aversion: float = 0.03
    scenario_allocation: bool = False
    maintenance_fraction: float = 0.75
    informed_fraction: float = 0.3
    flow_probability: float = 0.3
    background_takes: bool = False
    background_size: int | None = None
    background_sizes: tuple[int, ...] = ()
    background_spread: int = 1
    quote_distance: float = 1.0
    reference_feed: bool = True
    external_valuation: bool = True
    atomic_refresh: bool = True
    liquidate: bool = True
    participant_capital_cents: int = 50_000_000
    participant_inventory_limit: int = 500
    hedge_probes: bool = False
    capacity_policy: str = "none"
    hedge_capacity: int = 3
    hedge_order_size: int = 3
    hedge_horizon: float = 0.5
    initial_inventory: tuple[int, ...] = ()
    unwind_steps: int = 0
    unwind_retry_steps: int = 5
    generator_style: str = "nominal"
    competitor_learning: bool = False
    competitor_noise_ticks: float = 0.0
    joint_hedge_impact: bool = False
    quote_disclosure: bool = False
    impact_permanent: float = 0.0
    impact_transient: float = 0.0
    impact_decay: float = 20.0
    impact_visible: bool = True
    signal_mode: str = "none"
    target_inventory: int = 0
    directional_only: bool = False
    signal_strength: float = 1.0
    news_steps: tuple[int, ...] = ()
    news_jump_ticks: float = 8.0
    news_window_ms: int = 20
    news_policy: str = "none"
    funding_rate: float = 0.0
    cash_yield_rate: float = 0.0
    borrow_rate: float = 0.0
    capital_rate: float = 0.0
    operating_cost_per_second: float = 0.0
    quoting_obligation: float = 0.0
    obligation_exempt_news: bool = True
    interventions: tuple[tuple[int, int, int, int], ...] = ()
    matching: str = "fifo"
    tick_values: tuple[int, ...] = ()
    fee_values: tuple[tuple[int, int], ...] = ()
    world_interval_ms: int = 1
    refresh_period_steps: int = 10
    stale_after_ms: float | None = None
    kill_at_step: int | None = None
    feed_outages: tuple[tuple[int, int], ...] = ()
    gateway_outages: tuple[tuple[int, int], ...] = ()
    halt_windows: tuple[tuple[int, int], ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "symbols", tuple(self.symbols))
        object.__setattr__(self, "initial_inventory", tuple(self.initial_inventory))
        object.__setattr__(self, "news_steps", tuple(self.news_steps))
        object.__setattr__(self, "tick_values", tuple(self.tick_values))
        object.__setattr__(self, "background_sizes", tuple(self.background_sizes))
        object.__setattr__(self, "fee_values", tuple(tuple(x) for x in self.fee_values))
        object.__setattr__(self, "interventions", tuple(tuple(x) for x in self.interventions))
        if (
            type(self.unwind_steps) is not int
            or self.unwind_steps < 0
            or type(self.unwind_retry_steps) is not int
            or self.unwind_retry_steps < 1
            or type(self.news_window_ms) is not int
            or self.news_window_ms < 0
        ):
            raise ValueError("Unwind and news windows need nonnegative integer milliseconds.")
        if self.generator_style not in {"nominal", "queue_reactive", "self_exciting"}:
            raise ValueError("Unknown event generator.")
        if (
            self.signal_mode not in {"none", "forecast", "target"}
            or self.news_policy not in {"none", "widen", "reduce", "hedge"}
            or self.matching not in {"fifo", "pro_rata"}
        ):
            raise ValueError("Unknown signal, news or matching policy.")
        if (
            type(self.target_inventory) is not int
            or abs(self.target_inventory) > self.inventory_limit
            or not 0 <= self.quoting_obligation <= 1
        ):
            raise ValueError("Invalid target inventory or quoting obligation.")
        if any(
            not math.isfinite(x) or x < 0
            for x in [
                self.competitor_noise_ticks,
                self.impact_permanent,
                self.impact_transient,
                self.impact_decay,
                self.signal_strength,
                self.news_jump_ticks,
                self.funding_rate,
                self.cash_yield_rate,
                self.borrow_rate,
                self.capital_rate,
                self.operating_cost_per_second,
            ]
        ):
            raise ValueError("Economic and event parameters must be finite and nonnegative.")
        if any(
            type(x) is not int or not 0 <= x < self.steps + self.unwind_steps
            for x in self.news_steps
        ):
            raise ValueError("News timestamps must fall inside the modelled market horizon.")
        if len(set(self.news_steps)) != len(self.news_steps):
            raise ValueError("News timestamps must be unique.")
        if self.background_sizes and (
            len(self.background_sizes) != len(self.symbols)
            or any(type(x) is not int or x < 1 for x in self.background_sizes)
        ):
            raise ValueError("Per-book background sizes must match instruments.")
        if self.tick_values and (
            len(self.tick_values) != len(self.symbols)
            or any(type(x) is not int or x < 1 for x in self.tick_values)
        ):
            raise ValueError("Tick values must match the instrument list.")
        if self.fee_values and (
            len(self.fee_values) != len(self.symbols)
            or any(
                len(pair) != 2 or any(type(x) is not int for x in pair) for pair in self.fee_values
            )
        ):
            raise ValueError("Maker/taker fee pairs must match instruments.")
        for intervention in self.interventions:
            if (
                len(intervention) != 4
                or any(type(x) is not int for x in intervention)
                or not 0 <= intervention[0] < self.steps
                or not 0 <= intervention[1] < len(self.symbols)
                or intervention[2] not in {-1, 1}
                or intervention[3] < 1
            ):
                raise ValueError("Interventions need time, instrument index, sign and size.")
        for name in ["feed_outages", "gateway_outages", "halt_windows"]:
            windows = tuple(tuple(w) for w in getattr(self, name))
            object.__setattr__(self, name, windows)
            if any(
                len(w) != 2 or any(type(x) is not int for x in w) or not 0 <= w[0] < w[1]
                for w in windows
            ):
                raise ValueError("Operational windows need ordered nonnegative step bounds.")
        if self.stale_after_ms is not None and (
            not math.isfinite(self.stale_after_ms) or self.stale_after_ms <= 0
        ):
            raise ValueError("Stale-feed timeout must be finite and positive.")
        if self.kill_at_step is not None and (
            type(self.kill_at_step) is not int or not 0 <= self.kill_at_step < self.steps
        ):
            raise ValueError("Kill time must fall inside the quoting session.")
        if self.signal_mode == "target" and self.policy in {"hjb", "fixed"}:
            raise ValueError("The fixed/HJB references do not have a moving inventory target.")
        if self.matching == "pro_rata" and self.policy == "queue_optimal":
            raise ValueError("The Poisson queue-value policy assumes FIFO.")
        integer_fields = [
            self.steps,
            self.capital_cents,
            self.inventory_limit,
            self.gross_limit_cents,
            self.order_size,
            self.quote_interval,
            self.world_interval_ms,
            self.refresh_period_steps,
            self.participant_capital_cents,
            self.participant_inventory_limit,
            self.hedge_capacity,
            self.hedge_order_size,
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
            "baseline",
        }:
            raise ValueError("Unknown quoting policy.")
        if not self.symbols or len(set(self.symbols)) != len(self.symbols) or len(self.symbols) > 8:
            raise ValueError("Choose one to eight distinct instrument names.")
        if self.initial_inventory and (
            len(self.initial_inventory) != len(self.symbols)
            or any(
                type(q) is not int or abs(q) > self.inventory_limit for q in self.initial_inventory
            )
        ):
            raise ValueError("Initial positions must match instruments and hard limits.")
        if not np.isfinite(self.hedge_horizon) or self.hedge_horizon <= 0:
            raise ValueError("Hedging horizon must be finite and positive.")
        if self.joint_hedge_impact and not self.hedge:
            raise ValueError("Joint quote/hedge pricing requires a hedge book.")
        if self.hedge and len(self.symbols) != 2:
            raise ValueError("Hedging requires a second instrument.")
        if self.capacity_policy not in {"none", "static", "dynamic"}:
            raise ValueError("Unknown capacity policy.")
        if self.capacity_policy != "none" and (not self.hedge or len(self.symbols) != 2):
            raise ValueError("Capacity control needs two books with hedging enabled.")
        if self.hedge_probes and len(self.symbols) != 3:
            raise ValueError("Hedge calibration requires a separate third book.")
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
        if not all(0 <= v <= 1 for v in [self.informed_fraction, self.flow_probability]):
            raise ValueError("Flow probabilities must lie in [0,1].")
        if (
            type(self.background_spread) is not int
            or self.background_spread < 1
            or (
                self.background_size is not None
                and (type(self.background_size) is not int or self.background_size < 1)
            )
            or not np.isfinite(self.quote_distance)
            or self.quote_distance < 0
        ):
            raise ValueError("Invalid competitive depth, spread or quote distance.")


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
    market_events: list[dict[str, Any]] = field(default_factory=list)
    market_marks: list[tuple[int, str, float]] = field(default_factory=list)


@dataclass(order=True)
class Event:
    time: int
    priority: int
    sequence: int
    kind: str = field(compare=False)
    payload: Any = field(compare=False)


class Simulation:
    def __init__(
        self,
        config: Config,
        quoter: OptimalQuoter | None = None,
        controls: ResearchControls | None = None,
    ) -> None:
        self.config = config
        self.world_dt = config.world_interval_ms * STEP_NS
        instruments = [
            Instrument(symbol, value)
            for symbol, value in zip(
                config.symbols,
                config.tick_values or (config.tick_cents,) * len(config.symbols),
                strict=True,
            )
        ]
        self.exchange = Exchange(instruments, matching=config.matching)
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
            max(
                config.maker_fee_cents,
                config.taker_fee_cents,
                *(x for pair in config.fee_values for x in pair),
            ),
        )
        if config.accounting == "futures":
            self.risk.margin_per_unit = config.margin_per_unit
        self.participants: dict[str, CashLedger | FuturesAccount] = {}
        self.participant_risk: dict[str, RiskBook] = {}
        self.quoter = quoter or OptimalQuoter(
            risk_aversion=config.risk_aversion,
            adaptive=config.policy == "adaptive",
            latency_aware=config.policy == "latency_optimal",
            uncertainty_weight=1.0 if config.policy == "robust_optimal" else 0.0,
        )
        self.features = {s: CausalFeatures() for s in config.symbols}
        self.controls = controls or ResearchControls()
        self.recovery = {s: RecoveryTracker() for s in config.symbols}
        self.research_rejections = 0
        self.capacity_account = HedgeCapacity(config.hedge_capacity, config.hedge_capacity)
        self.capacity_actual_balance = config.hedge_capacity
        self.capacity_reserved: dict[str, int] = {}
        self.capacity_rng = np.random.default_rng(config.seed + 40000)
        self.signed_flow = {s: 0.0 for s in config.symbols}
        self.signals = {s: DirectionSignal() for s in config.symbols}
        self.flow_states = {s: FlowState() for s in config.symbols}
        self.beliefs = {s: QuoteBelief() for s in config.symbols}
        self.impact = {
            s: LinearImpact(config.impact_permanent, config.impact_transient, config.impact_decay)
            for s in config.symbols
        }
        self.impact_applied = {s: 0.0 for s in config.symbols}
        self.news_rng = np.random.default_rng(config.seed + 50000)
        self.competitor_rng = np.random.default_rng(config.seed + 70000)
        self.generator_rng = np.random.default_rng(config.seed + 80000)
        self.market_sign = {symbol: 0.0 for symbol in config.symbols}
        self.market_events: list[dict[str, Any]] = []
        self.signed_inventory_seconds = 0.0
        self.costs = CostAccrual()
        self.capital_cost = Fraction(0)
        self.cash_cost = 0
        self.impact_cost = 0
        self.capital_seconds = Fraction(0)
        self.service_seconds = 0.0
        self.service_eligible_seconds = 0.0
        self.stop_equity: Fraction | None = None
        self.flat_time: int | None = None
        if config.capacity_policy != "none" and self.controls.capacity is None:
            self.controls.capacity = solve_capacity(
                hedge_cost=2, terminal_cost=3, capacity=config.hedge_capacity
            )
        self.capacity_hedge = 0
        self.capacity_quote = (1, 1)
        self.exit_samples: dict[str, dict[str, Any]] = {}
        self.order_features: dict[str, list[float]] = {}
        self.mark_history: list[tuple[int, str, float]] = []
        self.trade_volume = {s: 0.0 for s in config.symbols}
        self.trade_intensity = {s: TradeIntensity() for s in config.symbols}
        self.path = (
            None
            if config.market_family == "simple"
            else generate_path(
                config.seed + 10_000,
                config.steps + config.unwind_steps,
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
                config.steps * config.world_interval_ms / 1000,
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
        self.killed = False
        self.hedge_pending = False
        self.exit_attempts = 0
        self.peak_inventory = 0
        self.inventory_seconds = 0.0
        self.quoted_notional_seconds = 0.0
        self.holding_pnl = Fraction(0)
        self.execution_edge = Fraction(0)
        self.batching = False
        self.order_purposes: dict[str, str] = {}
        self.execution_parts: dict[str, Fraction] = {
            "maker": Fraction(0),
            "hedge": Fraction(0),
            "exit": Fraction(0),
        }
        self.last_marks: dict[str, Fraction] = {}
        self.fundamental = np.full(len(config.symbols), 10_000.0)
        seeds = np.random.SeedSequence(config.seed).spawn(3)
        self.price_rng, self.flow_rng, self.depth_rng = [np.random.default_rng(s) for s in seeds]
        if config.initial_inventory:
            self.ensure_participant("initial_counterparty")
            for symbol, q in zip(config.symbols, config.initial_inventory, strict=True):
                if q:
                    own = Fill(
                        "initial-" + symbol,
                        "initial",
                        "mm",
                        symbol,
                        Side.BUY if q > 0 else Side.SELL,
                        10000,
                        abs(q),
                        0,
                        True,
                    )
                    other = Fill(
                        "peer-" + symbol,
                        "initial-peer",
                        "initial_counterparty",
                        symbol,
                        Side(-own.side),
                        10000,
                        abs(q),
                        0,
                        True,
                    )
                    self.ledger.apply(own)
                    self.local_ledger.apply(own)
                    self.participants["initial_counterparty"].apply(other)
                    self.last_marks[symbol] = Fraction(10000)
                    if config.accounting == "futures":
                        # The opening transfer price is known before any market feed arrives.
                        self.observed_marks[symbol] = Fraction(10000)
                    self.peak_inventory = max(self.peak_inventory, abs(q))
            if self.ledger.equity(self.last_marks) != config.capital_cents or self.ledger.cash < 0:
                raise ValueError("Initial positions require additional starting capital.")
            if (
                config.accounting == "futures"
                and sum(map(abs, config.initial_inventory)) * config.margin_per_unit
                > config.capital_cents
            ):
                raise ValueError("Initial futures positions exceed collateral.")

    def in_window(self, windows: tuple[tuple[int, int], ...], time: int | None = None) -> bool:
        step = (self.now if time is None else time) / self.world_dt
        return any(start <= step < end for start, end in windows)

    def gateway_time(self, proposed: int) -> int:
        for start, end in sorted(self.config.gateway_outages):
            if start * self.world_dt <= proposed < end * self.world_dt:
                proposed = end * self.world_dt
        return proposed

    def fee_rate(self, symbol: str, maker: bool) -> int:
        c = self.config
        if c.fee_values:
            return c.fee_values[c.symbols.index(symbol)][0 if maker else 1]
        return c.maker_fee_cents if maker else c.taker_fee_cents

    def tick_value(self, symbol: str) -> int:
        return self.ledger.instruments[symbol].tick_cents

    def news_active(self) -> bool:
        step = self.now / self.world_dt
        return any(
            abs(step - event) <= self.config.news_window_ms / self.config.world_interval_ms
            for event in self.config.news_steps
        )

    def advance_fair_values(self, step: int, shock: Any) -> None:
        c = self.config
        stressed = c.stress and c.steps // 3 <= step < c.steps // 2
        if c.generator_style == "queue_reactive":
            changes = []
            for symbol in c.symbols:
                book = self.exchange.snapshot(symbol, None if c.impact_visible else "mm")
                imbalance = book.imbalance
                up = self.generator_rng.poisson(c.volatility**2 / 2 * math.exp(imbalance))
                down = self.generator_rng.poisson(c.volatility**2 / 2 * math.exp(-imbalance))
                changes.append(up - down)
            self.fundamental += c.drift + np.asarray(changes)
        elif c.generator_style == "self_exciting":
            changes = []
            for symbol in c.symbols:
                probability = min(0.8, 0.03 + abs(self.market_sign[symbol]) * 0.05)
                move = int(self.generator_rng.random() < probability)
                sign = (
                    1
                    if self.generator_rng.random()
                    < (0.5 + 0.4 * math.tanh(self.market_sign[symbol]))
                    else -1
                )
                changes.append(move * sign)
                self.market_sign[symbol] *= 0.97
            self.fundamental += c.drift + np.asarray(changes)
        else:
            self.fundamental += c.drift + c.volatility * shock * (3 if stressed else 1)
        if step in c.news_steps:
            self.fundamental += self.news_rng.normal(0, c.news_jump_ticks, len(c.symbols))
        for i, symbol in enumerate(c.symbols):
            current = self.impact[symbol].advance(self.now / 1e9) if c.impact_visible else 0.0
            self.fundamental[i] += current - self.impact_applied[symbol]
            self.impact_applied[symbol] = current
        self.fundamental = np.clip(self.fundamental, 100, 1_000_000)

    def charge(self, amount: int, category: str) -> None:
        if not amount:
            return
        self.ledger.cash -= amount
        if category == "impact":
            self.impact_cost += amount
        else:
            self.cash_cost += amount
        self.own_report("cost", (amount, self.now))
        self.audit.append(
            {"time": self.now, "kind": "cash_cost", "category": category, "cents": amount}
        )

    def accrue_costs(self, nanoseconds: int) -> list[tuple[str, int]]:
        c = self.config
        horizon = (c.steps + c.unwind_steps) * self.world_dt
        duration = max(0, min(self.now + nanoseconds, horizon) - min(self.now, horizon))
        dt = Fraction(duration, 10**9)
        marks = self.last_marks
        gross = sum(
            abs(q) * marks.get(symbol, Fraction(0)) * self.tick_value(symbol)
            for symbol, q in self.ledger.positions.items()
        )
        margin = sum(abs(q) for q in self.ledger.positions.values()) * c.margin_per_unit
        capital = margin if c.accounting == "futures" else gross
        self.capital_seconds += dt * capital
        self.capital_cost += dt * capital * Fraction(str(c.capital_rate)) / 31557600
        if not (
            c.funding_rate or c.borrow_rate or c.operating_cost_per_second or c.cash_yield_rate
        ):
            return []
        borrowed = (
            sum(
                max(-q, 0) * marks.get(symbol, Fraction(0)) * self.tick_value(symbol)
                for symbol, q in self.ledger.positions.items()
            )
            if c.accounting == "cash"
            else 0
        )
        loan = max(-self.ledger.cash, 0) + (margin if c.accounting == "futures" else 0)
        expenses = [
            (name, self.costs.add(name, value))
            for name, value in [
                ("funding", dt * loan * Fraction(str(c.funding_rate)) / 31557600),
                ("borrow", dt * borrowed * Fraction(str(c.borrow_rate)) / 31557600),
                ("operations", dt * Fraction(str(c.operating_cost_per_second))),
            ]
        ]
        income = dt * max(self.ledger.cash, 0) * Fraction(str(c.cash_yield_rate)) / 31557600
        return expenses + [("interest_income", -self.costs.add("interest_income", income))]

    def before_event(self, kind: str, payload: Any) -> None:
        """Asset lifecycle hook, before this exchange event is processed."""

    def custom_event(self, kind: str, payload: Any) -> bool:
        return False

    def before_finalize(self) -> None:
        """Asset-specific final checks, after all execution reports drain."""

    def schedule(self, time: int, priority: int, kind: str, payload: Any = None) -> None:
        if type(time) is not int or time < self.now:
            raise ValueError("An event cannot be scheduled into the past.")
        self._event_sequence += 1
        heapq.heappush(self.events, Event(time, priority, self._event_sequence, kind, payload))

    def marks(self) -> dict[str, Fraction]:
        marks = dict(self.last_marks)
        for symbol in self.config.symbols:
            mid = self.exchange.snapshot(
                symbol, "mm" if self.config.external_valuation else None
            ).mid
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
                    * self.tick_value(symbol)
                )
        self.last_marks.update(marks)

    def deliver_book(self, symbol: str) -> None:
        if self.batching or self.in_window(self.config.feed_outages):
            return
        delivery = self.now + self.delay(self.config.feed_delay)
        self.schedule(delivery, 1, "feed", self.exchange.snapshot(symbol))
        if self.config.reference_feed:
            self.schedule(delivery, 1, "reference", self.exchange.snapshot(symbol, "mm"))

    def delay(self, base: float) -> int:
        factor = 1.0
        if self.config.variable_latency and self.path is not None:
            factor = float(
                self.path.delay[min(self.now // self.world_dt, len(self.path.delay) - 1)]
            )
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
        if owner != "mm":
            self.ensure_participant(owner)
            reason = self.participant_risk[owner].reserve(
                oid, Reservation(symbol, side, price, quantity), self.marks()
            )
            if reason:
                self.audit.append(
                    {
                        "time": self.now,
                        "kind": "participant_rejection",
                        "owner": owner,
                        "reason": reason,
                    }
                )
                return
        self.record_mark_change()
        order, fills = self.exchange.submit(
            oid, owner, symbol, side, price, quantity, self.now, post_only=post_only, ioc=ioc
        )
        self.market_events.append(
            {
                "time": self.now,
                "kind": "new",
                "owner": owner,
                "order_id": oid,
                "symbol": symbol,
                "side": int(side),
                "price": price,
                "quantity": quantity,
                "status": str(order.status),
            }
        )
        touched = {oid}
        # The old mark is our declared mark for every fill in this matching event.
        mark = self.last_marks.get(symbol, Fraction(price))
        for fill in fills:
            if fill.owner != "mm":
                self.ensure_participant(fill.owner)
        accounts = [self.ledger, *self.participants.values()]
        valuation = {**self.last_marks, symbol: mark}
        before = sum(account.equity(valuation) for account in accounts) if fills else Fraction(0)
        transaction_fees = 0
        for fill in fills:
            touched.add(fill.order_id)
            if fill.maker:
                self.market_events.append(
                    {
                        "time": self.now,
                        "kind": "trade",
                        "symbol": symbol,
                        "side": -int(fill.side),
                        "price": fill.price,
                        "quantity": fill.quantity,
                    }
                )
                self.market_sign[symbol] += -int(fill.side) * fill.quantity * 0.1
                self.schedule(
                    self.now + self.delay(self.config.feed_delay),
                    1,
                    "trade",
                    (fill.symbol, int(fill.side), fill.price, fill.quantity, self.now),
                )
            if fill.owner == "mm":
                fee_rate = self.fee_rate(fill.symbol, fill.maker)
                fee = fee_rate * fill.quantity
                self.ledger.apply(fill, fee)
                if fill.order_id in self.capacity_reserved:
                    self.capacity_actual_balance -= fill.quantity
                    if self.capacity_actual_balance < 0:
                        raise AssertionError("The broker executed beyond funded hedge capacity.")
                transaction_fees += fee
                self.peak_inventory = max(
                    self.peak_inventory, abs(self.ledger.positions.get(fill.symbol, 0))
                )
                if self.peak_inventory > self.config.inventory_limit:
                    raise AssertionError("A fill exceeded reserved inventory capacity.")
                edge = fill.side * fill.quantity * (mark - fill.price) * self.tick_value(symbol)
                self.execution_edge += edge
                purpose = self.order_purposes.get(fill.order_id, "maker")
                self.execution_parts[purpose] += edge
                row = asdict(fill)
                row["fee_cents"] = fee
                row["pre_mid"] = float(mark)
                row["features"] = self.order_features.get(fill.order_id)
                row["purpose"] = purpose
                row["counterparty"] = owner if fill.maker else "resting_liquidity"
                self.fill_log.append(row)
                self.own_report("fill", (fill, fee))
            else:
                self.participants[fill.owner].apply(fill)
        if (
            fills
            and sum(account.equity(valuation) for account in accounts) != before - transaction_fees
        ):
            raise AssertionError("Matching created or destroyed participant wealth.")
        own_aggressive = [f for f in fills if f.owner == "mm" and not f.maker]
        if own_aggressive and self.config.impact_visible:
            signed = sum(int(f.side) * f.quantity for f in own_aggressive)
            model = self.impact[symbol]
            shift, adjustment = model.trade(signed, self.now / 1e9)
            index = self.config.symbols.index(symbol)
            self.fundamental[index] += shift - self.impact_applied[symbol]
            self.impact_applied[symbol] = shift
            self.charge(math.ceil(adjustment * self.tick_value(symbol)), "impact")
        if fills and self.config.generator_style == "self_exciting":
            self.flow_states[symbol].observe(sum(f.quantity for f in fills if f.maker))
        for key in sorted(touched):
            self.report(self.exchange.orders[key])
            external = self.exchange.orders[key]
            if external.owner != "mm":
                risk = self.participant_risk[external.owner]
                if key in risk.pending:
                    risk.reconcile(key, external.remaining if external.status == Status.LIVE else 0)
        self.record_mark_change()
        self.deliver_book(symbol)

    def ensure_participant(self, owner: str) -> None:
        if owner in self.participants:
            return
        c = self.config
        definitions = self.ledger.instruments
        account = (
            FuturesAccount(Fraction(c.participant_capital_cents), definitions)
            if c.accounting == "futures"
            else CashLedger(c.participant_capital_cents, definitions, allow_short=True)
        )
        self.participants[owner] = account
        self.participant_risk[owner] = RiskBook(account, c.participant_inventory_limit, 10**12)
        if c.accounting == "futures":
            self.participant_risk[owner].margin_per_unit = c.margin_per_unit

    def cancel_exchange(self, order_id: str) -> None:
        self.record_mark_change()
        cancelled = self.exchange.cancel(order_id, self.now)
        order = self.exchange.orders[order_id]
        if cancelled:
            self.market_events.append(
                {
                    "time": self.now,
                    "kind": "cancel",
                    "owner": order.owner,
                    "order_id": order_id,
                    "symbol": order.symbol,
                    "side": int(order.side),
                    "price": order.price,
                    "quantity": order.remaining,
                }
            )
        if order.owner != "mm":
            self.ensure_participant(order.owner)
            if order_id in self.participant_risk[order.owner].pending:
                self.participant_risk[order.owner].reconcile(order_id, 0)
        self.report(order)
        self.record_mark_change()
        self.deliver_book(order.symbol)

    def send(
        self,
        symbol: str,
        side: Side,
        price: int,
        quantity: int,
        *,
        aggressive: bool = False,
        purpose: str = "maker",
    ) -> bool:
        if self.killed and purpose != "exit":
            self.rejections["kill_switch"] += 1
            return False
        feature = self.features[symbol].last
        if (
            purpose != "exit"
            and self.config.stale_after_ms is not None
            and (
                feature is None
                or self.now - feature.timestamp > self.config.stale_after_ms * STEP_NS
            )
        ):
            self.rejections["stale_feed"] += 1
            return False
        self._order_sequence += 1
        oid = f"mm-{self._order_sequence}"
        capacity_order = (
            self.config.capacity_policy != "none"
            and symbol == self.config.symbols[1]
            and purpose in {"hedge", "exit"}
        )
        if capacity_order:
            free = int(self.capacity_account.available - sum(self.capacity_reserved.values()))
            quantity = min(quantity, free)
            if quantity < 1:
                self.research_rejections += 1
                return False
        if self.config.capacity_policy != "none":
            solution = self.controls.capacity
            assert solution is not None
            lo = sum(self.risk.extremes(s)[0] for s in self.config.symbols)
            hi = sum(self.risk.extremes(s)[1] for s in self.config.symbols)
            while quantity > 0:
                next_lo = lo - (quantity if side == Side.SELL else 0)
                next_hi = hi + (quantity if side == Side.BUY else 0)
                if (next_lo >= -solution.limit or next_lo >= lo) and (
                    next_hi <= solution.limit or next_hi <= hi
                ):
                    break
                quantity -= 1
            if quantity < 1:
                self.research_rejections += 1
                return False
        self.order_purposes[oid] = purpose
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
        if capacity_order:
            self.capacity_reserved[oid] = quantity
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
                "purpose": purpose,
                "observed_mid": None
                if feature_state.last is None or feature_state.last.mid is None
                else float(feature_state.last.mid),
            }
        )
        self.schedule(
            self.gateway_time(self.now + self.delay(self.config.order_delay)),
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
            self.schedule(
                self.gateway_time(self.now + self.delay(self.config.cancel_delay)), 0, "cancel", oid
            )

    def world(self, step: int) -> None:
        c = self.config
        self.batching = c.atomic_refresh
        self.exchange.halted = self.in_window(c.halt_windows)
        # Draw every exogenous customer opportunity even when no executable book exists.
        opportunities = self.flow_rng.random((len(c.symbols), 3))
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
        self.advance_fair_values(step, shock)
        if step % c.refresh_period_steps == 0 or self.path is not None:
            for symbol, fundamental in zip(c.symbols, self.fundamental, strict=True):
                if self.path is not None:
                    if step < self.next_refresh[symbol]:
                        continue
                    self.next_refresh[symbol] = step + int(
                        self.depth_rng.geometric(1 / c.refresh_period_steps)
                    )
                prior_book = self.exchange.snapshot(symbol)
                for order in list(self.exchange.live(symbol)):
                    if order.owner == "background":
                        self.cancel_exchange(order.order_id)
                competitor_centre = float(fundamental) + self.competitor_rng.normal(
                    0, c.competitor_noise_ticks
                )
                if c.competitor_learning:
                    own = [o for o in self.exchange.live(symbol) if o.owner == "mm"]
                    bids, asks = (
                        [o.price for o in own if o.side == Side.BUY],
                        [o.price for o in own if o.side == Side.SELL],
                    )
                    if c.quote_disclosure and bids and asks:
                        self.beliefs[symbol].update((max(bids) + min(asks)) / 2)
                    belief = self.beliefs[symbol].estimate
                    if belief is not None:
                        competitor_centre = 0.7 * competitor_centre + 0.3 * belief
                centre = round(competitor_centre)
                for side in [Side.BUY, Side.SELL]:
                    for level in range(1, 4):
                        size = (
                            int(self.depth_rng.integers(3, 10))
                            if stressed
                            else int(self.depth_rng.integers(8, 24))
                        )
                        if self.path is not None:
                            size = max(1, round(size * float(self.path.depth[step])))
                        if c.generator_style == "queue_reactive":
                            prior_levels = prior_book.bids if side == Side.BUY else prior_book.asks
                            previous_depth = sum(q for _, q in prior_levels)
                            replenishment = min(
                                2.0, max(0.5, math.sqrt(48 / max(1, previous_depth)))
                            )
                            size = max(1, round(size * replenishment))
                        if self.news_active():
                            size = max(1, size // 3)
                        if c.background_size is not None:
                            size = c.background_size
                        if c.background_sizes:
                            size = c.background_sizes[c.symbols.index(symbol)]
                        if centre - int(side) * (level + c.background_spread - 1) < 1:
                            continue
                        oid = f"bg-{symbol}-{step}-{int(side)}-{level}"
                        self.submit_exchange(
                            (
                                oid,
                                "background",
                                symbol,
                                side,
                                centre - int(side) * (level + c.background_spread - 1),
                                size,
                                not c.background_takes,
                                False,
                            )
                        )
        for i, (symbol, fundamental) in enumerate(zip(c.symbols, self.fundamental, strict=True)):
            snap = self.exchange.snapshot(symbol)
            probability = 0.7 if stressed else c.flow_probability
            if c.generator_style != "nominal":
                depth = sum(q for _, q in snap.bids + snap.asks)
                probability = self.flow_states[symbol].probability(
                    self.now / 1e9, probability, depth, c.generator_style == "queue_reactive"
                )
            if snap.mid is None or opportunities[i, 0] > probability:
                continue
            displacement = float(fundamental) - float(snap.mid)
            informed = 1 / (1 + math.exp(-max(-20, min(20, displacement))))
            buy_probability = 0.5 + c.informed_fraction * (informed - 0.5)
            if self.path is not None:
                buy_probability = float(
                    np.clip(
                        buy_probability + c.informed_fraction * 0.2 * self.path.flow_bias[step],
                        0.01,
                        0.99,
                    )
                )
            side = Side.BUY if opportunities[i, 1] < buy_probability else Side.SELL
            size = 1 + int(opportunities[i, 2] * (6 if stressed else 3))
            oid = f"taker-{symbol}-{step}"
            self.submit_exchange(
                (
                    oid,
                    "consumer",
                    symbol,
                    side,
                    snap.asks[-1][0] + 1 if side == Side.BUY else max(1, snap.bids[-1][0] - 1),
                    size,
                    False,
                    True,
                )
            )
        self.record_mark_change()
        self.batching = False
        for symbol in c.symbols:
            self.deliver_book(symbol)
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
        if self.config.directional_only or self.in_window(self.config.halt_windows):
            return None
        feature = self.features[symbol].last
        if self.config.stale_after_ms is not None and (
            feature is None or self.now - feature.timestamp > self.config.stale_after_ms * STEP_NS
        ):
            return None
        result = self.base_desired(symbol)
        if result is None:
            return None
        c = self.config
        bid, ask, buy, sell = result
        signal = self.signals[symbol].value * c.signal_strength
        if c.signal_mode == "forecast" and (
            c.policy
            in {"adaptive", "optimal", "latency_optimal", "robust_optimal", "queue_optimal", "hjb"}
            or c.joint_hedge_impact
        ):
            bid, ask = max(1, math.floor(bid + signal)), max(2, math.ceil(ask + signal))
        if self.news_active() and c.news_policy != "none":
            if c.news_policy == "widen":
                bid, ask = max(1, bid - 3), ask + 3
            elif c.news_policy == "reduce":
                buy, sell = min(buy, 1), min(sell, 1)
            else:
                q = self.local_ledger.positions.get(symbol, 0)
                buy, sell = (0 if q > 0 else buy), (0 if q < 0 else sell)
        return bid, ask, buy, sell

    def base_desired(self, symbol: str) -> tuple[int, int, int, int] | None:
        if self.config.policy == "none":
            return None
        snap = (
            self.features[symbol].last if self.config.reference_feed else self.observed.get(symbol)
        )
        if snap is None or snap.mid is None:
            return None
        c = self.config
        if c.joint_hedge_impact:
            secondary = c.symbols[1]
            unit_ratio = self.tick_value(secondary) / self.tick_value(symbol)
            ratio = c.correlation / unit_ratio if c.hedge_ratio is None else c.hedge_ratio
            variance = max(1.0, self.features[symbol].variance_rate) * c.hedge_horizon
            hedge_variance = (
                max(1.0, self.features[secondary].variance_rate) * c.hedge_horizon * unit_ratio**2
            )
            covariance = float(
                np.clip(
                    ratio * hedge_variance,
                    -math.sqrt(variance * hedge_variance),
                    math.sqrt(variance * hedge_variance),
                )
            )
            choice = joint_quote_hedge(
                float(snap.mid),
                self.local_ledger.positions.get(symbol, 0),
                self.local_ledger.positions.get(secondary, 0),
                variance,
                covariance,
                hedge_variance,
                unit_ratio + self.fee_rate(secondary, False) / self.tick_value(symbol),
                (c.impact_permanent + c.impact_transient) * unit_ratio,
                c.risk_aversion,
                c.order_size,
                c.inventory_limit,
                c.hedge_order_size,
            )
            return choice.bid, choice.ask, choice.bid_size, choice.ask_size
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
                self.fee_rate(symbol, True) / self.tick_value(symbol),
                self.estimated_cancel_delay,
                inventory_target=(
                    max(
                        -c.inventory_limit,
                        min(
                            c.inventory_limit,
                            c.target_inventory
                            + round(2 * self.signals[symbol].value * c.signal_strength),
                        ),
                    )
                    if c.signal_mode == "target"
                    else 0
                ),
                risk_inventory=(
                    float(self.local_ledger.positions.get(symbol, 0))
                    + c.correlation
                    * sum(
                        q * self.tick_value(s) / self.tick_value(symbol)
                        for s, q in self.local_ledger.positions.items()
                        if s != symbol
                    )
                    if c.coordinated
                    else None
                ),
            )
            self.risk.symbol_limits[symbol] = decision.soft_limit
            return decision.bid, decision.ask, decision.bid_size, decision.ask_size
        if self.hjb is not None:
            t = min(c.steps - 1, self.now // self.world_dt)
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
        if c.signal_mode == "target":
            q -= max(
                -c.inventory_limit,
                min(
                    c.inventory_limit,
                    c.target_inventory + round(2 * self.signals[symbol].value * c.signal_strength),
                ),
            )
        if (c.coordinated or c.hedge) and len(c.symbols) == 2:
            other = c.symbols[1] if symbol == c.symbols[0] else c.symbols[0]
            q += (
                c.correlation
                * self.local_ledger.positions.get(other, 0)
                * self.tick_value(other)
                / self.tick_value(symbol)
            )
        mid, half = float(snap.mid), c.quote_distance
        centre = mid if c.policy == "fixed" else mid - 0.3 * q
        if c.policy == "baseline":
            half = max(1.0, c.quote_distance)
            centre = mid - 0.15 * q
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
        if c.signal_mode == "forecast":
            centre += self.signals[symbol].value * c.signal_strength
        return max(1, math.floor(centre - half)), math.ceil(centre + half), bid_size, ask_size

    def quoted_symbols(self) -> tuple[str, ...]:
        c = self.config
        if c.hedge_probes:
            return c.symbols[:2]
        return c.symbols[:1] if c.hedge or not c.quote_secondary else c.symbols

    def decision(self) -> None:
        c = self.config
        if not self.trading:
            return
        if self.margin_guard():
            return
        self.capacity_action()
        if c.scenario_allocation and self.now % (50 * STEP_NS) == 0:
            self.coordinate()
        for symbol in self.quoted_symbols():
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
                buy_size, sell_size = self.controls.restrict(self, symbol, (buy_size, sell_size))
                if c.scenario_allocation:
                    buy_size, sell_size = (
                        min(buy_size, self.allocation_sizes[symbol]),
                        min(sell_size, self.allocation_sizes[symbol]),
                    )
                if c.capacity_policy != "none":
                    buy_size *= self.capacity_quote[0]
                    sell_size *= self.capacity_quote[1]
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
                            rate = self.trade_intensity[symbol].at(self.now)
                            q = self.local_ledger.positions.get(symbol, 0)
                            penalty = (
                                self.quoter.risk_aversion
                                * self.features[symbol].variance_rate
                                * self.quoter.inventory_horizon
                            )
                            keep_risk = queue_risk_cost(
                                order.ahead,
                                order.reservation.remaining,
                                rate,
                                0.02,
                                q,
                                int(side),
                                penalty,
                            )
                            keep = keep_order_value(
                                order.ahead,
                                order.reservation.remaining,
                                rate,
                                0.02,
                                int(side) * (mid - order.reservation.price)
                                - self.fee_rate(symbol, True) / self.tick_value(symbol),
                                keep_risk,
                                1.0,
                                self.estimated_cancel_delay,
                            )
                            depth = sum(
                                q
                                for p, q in (
                                    queue_snap.bids if side == Side.BUY else queue_snap.asks
                                )
                                if p == price
                            )
                            replace_risk = queue_risk_cost(
                                depth, size, rate, 0.02, q, int(side), penalty
                            )
                            replace_value = keep_order_value(
                                depth,
                                size,
                                rate,
                                0.02,
                                int(side) * (mid - price)
                                - self.fee_rate(symbol, True) / self.tick_value(symbol),
                                replace_risk,
                                1.0,
                                self.estimated_cancel_delay,
                            )
                            change = replace_value > keep
                        if c.policy in {"robust_optimal", "optimal", "queue_optimal"}:
                            change = change or (
                                (self.now - order.sent) / 1e9
                                > self.quoter.quote_lifetime(self.features[symbol], self.now)
                            )
                        if change or size < order.reservation.remaining:
                            self.cancel_local(oid)
                else:
                    self.send(symbol, side, price, size)
        if c.directional_only:
            for symbol in self.quoted_symbols():
                book = self.observed.get(symbol)
                if (
                    book is None
                    or book.mid is None
                    or any(o.reservation.symbol == symbol for o in self.local_orders.values())
                ):
                    continue
                target = max(
                    -c.inventory_limit,
                    min(
                        c.inventory_limit,
                        c.target_inventory
                        + round(2 * self.signals[symbol].value * c.signal_strength),
                    ),
                )
                delta = target - self.local_ledger.positions.get(symbol, 0)
                if delta:
                    side = Side.BUY if delta > 0 else Side.SELL
                    price = book.asks[-1][0] + 10 if delta > 0 else max(1, book.bids[-1][0] - 10)
                    self.send(symbol, side, price, abs(delta), aggressive=True, purpose="hedge")
        if c.hedge_probes and self.now % (40 * STEP_NS) == 0:
            symbol = c.symbols[-1]
            book = self.observed.get(symbol)
            if book is not None and book.mid is not None:
                side = Side.BUY if self.action_rng.random() < 0.5 else Side.SELL
                price = book.asks[0][0] + 10 if side == Side.BUY else max(1, book.bids[0][0] - 10)
                self.send(symbol, side, price, 1, aggressive=True, purpose="hedge")
        if c.hedge:
            symbol = c.symbols[1]
            pending = any(o.reservation.symbol == symbol for o in self.local_orders.values())
            unit_ratio = self.tick_value(symbol) / self.tick_value(c.symbols[0])
            ratio = c.correlation / unit_ratio if c.hedge_ratio is None else c.hedge_ratio
            target = round(-ratio * self.local_ledger.positions.get(c.symbols[0], 0))
            delta = target - self.local_ledger.positions.get(symbol, 0)
            if c.hedge_ratio is not None:
                variance = max(self.features[symbol].variance_rate, 1)
                cost = 1 + self.fee_rate(symbol, False) / self.tick_value(symbol)
                forecasts = self.quoter.forecasts
                book = self.features[symbol].last
                if (
                    forecasts is not None
                    and forecasts.hedge is not None
                    and book is not None
                    and book.mid is not None
                ):
                    hedge_side = (
                        -1 if self.local_ledger.positions.get(c.symbols[0], 0) * ratio >= 0 else 1
                    )
                    half = (book.asks[0][0] - book.bids[0][0]) / 2
                    x = self.features[symbol].vector(hedge_side, -half - 10, 0, self.now)
                    cost = max(0, float(forecasts.hedge.predict(x)[0]))
                variance *= unit_ratio**2
                cost *= unit_ratio
                delta = choose_hedge(
                    self.local_ledger.positions.get(c.symbols[0], 0),
                    self.local_ledger.positions.get(symbol, 0),
                    ratio * variance,
                    variance,
                    cost,
                    c.risk_aversion
                    * c.hedge_horizon
                    * (4 if self.news_active() and c.news_policy == "hedge" else 1),
                    c.hedge_order_size,
                    impact=(c.impact_permanent + c.impact_transient) * unit_ratio
                    if c.joint_hedge_impact
                    else 0,
                )
            if c.capacity_policy != "none":
                delta = self.capacity_hedge
            snap = self.observed.get(symbol)
            if (
                not pending
                and abs(delta)
                >= (1 if c.hedge_ratio is not None or c.capacity_policy != "none" else 2)
                and snap
                and snap.mid is not None
            ):
                side = Side.BUY if delta > 0 else Side.SELL
                price = snap.asks[0][0] + 10 if side == Side.BUY else max(1, snap.bids[0][0] - 10)
                self.send(
                    symbol,
                    side,
                    price,
                    min(abs(delta), c.hedge_order_size),
                    aggressive=True,
                    purpose="hedge",
                )

    def capacity_action(self) -> None:
        c = self.config
        if c.capacity_policy == "none":
            return
        solution = self.controls.capacity
        assert solution is not None
        q = sum(self.local_ledger.positions.get(s, 0) for s in c.symbols)
        free = int(self.capacity_account.available - sum(self.capacity_reserved.values()))
        if abs(q) > solution.limit:
            self.capacity_hedge = -int(np.sign(q)) * min(abs(q), free)
            self.capacity_quote = (int(q < 0), int(q > 0))
        elif c.capacity_policy == "dynamic":
            regime = int(self.signed_flow[c.symbols[0]] > 0)
            hedge, bid, ask = map(int, solution.actions[0, q + solution.limit, free, regime])
            self.capacity_hedge = hedge
            self.capacity_quote = (bid, ask)
        else:
            hedge = -int(np.sign(q)) if abs(q) == solution.limit and free else 0
            self.capacity_hedge = hedge
            self.capacity_quote = (
                int(q + hedge < solution.limit),
                int(q + hedge > -solution.limit),
            )
        self.audit.append(
            {
                "kind": "capacity_state",
                "time": self.now,
                "balance": self.capacity_account.available,
                "reserved": sum(self.capacity_reserved.values()),
                "net_position": q,
            }
        )

    def margin_guard(self) -> bool:
        if not isinstance(self.local_ledger, FuturesAccount):
            if any(
                s not in self.observed_marks for s, q in self.local_ledger.positions.items() if q
            ):
                return False
            if self.local_ledger.cash < 0 or self.local_ledger.equity(self.observed_marks) <= 0:
                self.audit.append({"time": self.now, "kind": "margin_call"})
                self.stop()
                return True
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
        unit = np.array([float(self.observed_marks[s]) * self.tick_value(s) for s in c.symbols])
        current = np.array([self.local_ledger.positions.get(s, 0) for s in c.symbols]) * unit
        lower = np.array([self.risk.extremes(s)[0] for s in c.symbols]) * unit
        upper = np.array([self.risk.extremes(s)[1] for s in c.symbols]) * unit
        menus = []
        covariance = np.full((n, n), c.correlation)
        np.fill_diagonal(covariance, 1)
        eigenvalues, vectors = np.linalg.eigh(covariance)
        root = vectors @ np.diag(np.sqrt(np.maximum(eigenvalues, 0)))
        normal = np.random.default_rng(42).normal(size=(24, n)) @ root.T
        basis = 3 * np.eye(n)
        joint = np.concatenate(
            [normal, -normal, basis, -basis, np.full((1, n), 3), np.full((1, n), -3)]
        )
        for i, symbol in enumerate(c.symbols):
            menu = []
            volatility = np.sqrt(
                max(self.features[symbol].variance_rate, 1) * 0.02
            ) * self.tick_value(symbol)
            shocks = joint[:, i]
            desired = self.desired(symbol)
            expected_edge = 0.0
            fill_probability = 0.0
            if desired is not None:
                bid, ask, buy_size, sell_size = desired
                book = self.features[symbol].last
                if book is not None and book.mid is not None:
                    mid = float(book.mid)
                    for side, price, allowed in [(1, bid, buy_size), (-1, ask, sell_size)]:
                        if not allowed:
                            continue
                        levels = book.bids if side == 1 else book.asks
                        ahead = sum(q for p, q in levels if p == price)
                        x = self.features[symbol].vector(
                            side, side * (mid - price), ahead, self.now
                        )
                        p, markout, error = (
                            self.quoter.forecasts.estimate(x)
                            if self.quoter.forecasts
                            else (0.2, 0.0, 0.0)
                        )
                        expected_edge += (
                            p
                            * (
                                side * (mid - price)
                                + markout
                                - self.fee_rate(symbol, True) / self.tick_value(symbol)
                                - self.quoter.uncertainty_weight * error
                            )
                            * self.tick_value(symbol)
                        )
                        fill_probability += p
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
                    - max(active_buys, active_sells) * volatility * abs(shocks)
                    + size * (expected_edge - fill_probability * volatility * abs(shocks))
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
                o.price * o.remaining * self.tick_value(o.symbol)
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
        if self.trading:
            for symbol in self.config.symbols:
                q = self.local_ledger.positions.get(symbol, 0)
                self.exit_samples[symbol] = {
                    "features": exit_features(self, symbol, q),
                    "time": self.now,
                    "position": q,
                    "actual_position": self.ledger.positions.get(symbol, 0),
                    "mark": float(self.marks().get(symbol, Fraction(0))),
                    "equity": float(self.ledger.equity(self.marks())),
                }
                self.recovery[symbol].finish(self.now)
        if self.trading:
            self.stop_equity = self.ledger.equity(self.marks())
        self.trading = False
        for oid in list(self.local_orders):
            self.cancel_local(oid)
        # Wait for final arrivals/cancellations before sending executable exits.
        delay = self.config.order_delay + self.config.cancel_delay + self.config.report_delay + 2
        self.schedule(self.now + int(round(delay * STEP_NS)), 3, "flatten")

    def flatten(self) -> None:
        if (
            self.now > (self.config.steps + max(100, self.config.unwind_steps)) * self.world_dt
            and self.config.capacity_policy != "none"
        ):
            return
        if not self.config.liquidate:
            return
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
                    self.send(symbol, side, price, abs(position), aggressive=True, purpose="exit")

    def run(self) -> Result:
        c = self.config
        for step in range(c.steps):
            self.schedule(step * self.world_dt, 0, "world", step)
            if step % c.quote_interval == 0:
                self.schedule(step * self.world_dt, 3, "decision")
        self.schedule(c.steps * self.world_dt, -1, "stop")
        if c.kill_at_step is not None:
            self.schedule(c.kill_at_step * self.world_dt, -1, "kill")
        for step in range(c.steps, c.steps + c.unwind_steps):
            self.schedule(step * self.world_dt, 0, "world", step)
            if (step - c.steps) % c.unwind_retry_steps == 0:
                self.schedule(step * self.world_dt, 3, "flatten")
        for intervention in c.interventions:
            self.schedule(intervention[0] * self.world_dt, 3, "intervention", intervention)

        if c.capacity_policy != "none":
            for step in range(10, c.steps + 101, 10):
                if self.capacity_rng.random() < 0.2:
                    self.schedule(
                        step * STEP_NS + int(c.report_delay * STEP_NS), 2, "capacity_refill"
                    )
        while self.events:
            event = heapq.heappop(self.events)
            elapsed = (event.time - self.now) / 1e9
            charges = self.accrue_costs(event.time - self.now)
            if self.trading:
                eligible = (
                    bool(self.quoted_symbols())
                    and not self.in_window(c.halt_windows)
                    and not (c.obligation_exempt_news and self.news_active())
                )
                self.service_eligible_seconds += elapsed * eligible
                two_sided = all(
                    {o.side for o in self.exchange.live(symbol) if o.owner == "mm"}
                    == {Side.BUY, Side.SELL}
                    for symbol in self.quoted_symbols()
                )
                self.service_seconds += elapsed * eligible * two_sided
            self.signed_inventory_seconds += elapsed * sum(self.ledger.positions.values())
            self.inventory_seconds += elapsed * sum(abs(q) for q in self.ledger.positions.values())
            self.quoted_notional_seconds += elapsed * sum(
                o.price * o.remaining * self.tick_value(s)
                for s in c.symbols
                for o in self.exchange.live(s)
                if o.owner == "mm"
            )
            self.now = event.time
            for category, amount in charges:
                self.charge(amount, category)
            kind, payload = event.kind, event.payload
            self.before_event(kind, payload)
            self.audit.append({"time": self.now, "kind": kind})
            if kind in {"feed", "reference", "report", "fill"}:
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
                current = self.observed.get(payload.symbol)
                if current is None or payload.timestamp >= current.timestamp:
                    self.observed[payload.symbol] = payload
                    if payload.mid is not None:
                        self.observed_marks[payload.symbol] = payload.mid
                    self.audit[-1]["book"] = {
                        "symbol": payload.symbol,
                        "bids": payload.bids,
                        "asks": payload.asks,
                    }
                if not c.reference_feed:
                    updated = self.features[payload.symbol].update(payload, self.now)
                    if updated and payload.mid is not None and self.trading:
                        self.signals[payload.symbol].observe(float(payload.mid), self.now)
            elif kind == "reference":
                if self.features[payload.symbol].update(payload, self.now) and self.trading:
                    if payload.mid is not None:
                        self.signals[payload.symbol].observe(float(payload.mid), self.now)
                    self.recovery[payload.symbol].observe(
                        payload, self.now, np.sqrt(self.features[payload.symbol].variance_rate)
                    )
            elif kind == "cost":
                amount, source_time = payload
                if source_time > self.now:
                    raise AssertionError("Future financing report delivered.")
                self.local_ledger.cash -= amount
            elif kind == "intervention":
                _, index, sign, size = payload
                symbol = c.symbols[index]
                book = self.observed.get(symbol)
                if book is not None and book.mid is not None:
                    price = book.asks[-1][0] + 10 if sign == 1 else max(1, book.bids[-1][0] - 10)
                    self.send(symbol, Side(sign), price, size, aggressive=True, purpose="hedge")
            elif kind == "capacity_refill":
                amount = min(1, c.hedge_capacity - self.capacity_actual_balance)
                self.capacity_actual_balance += amount
                self.own_report("capacity_credit", (amount, self.now))
            elif kind == "capacity_credit":
                amount, source_time = payload
                if source_time > self.now:
                    raise AssertionError("Future capacity credit delivered.")
                self.capacity_account.replenish(amount, 1)
                if not self.trading:
                    self.flatten()
            elif kind == "trade":
                symbol, passive_side, price, quantity, source_time = payload
                if source_time > self.now:
                    raise AssertionError("Future trade delivered.")
                self.trade_intensity[symbol].observe(quantity, self.now)
                self.signed_flow[symbol] = 0.95 * self.signed_flow[symbol] + passive_side * quantity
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
                execution = payload[0]
                if execution.order_id in self.capacity_reserved:
                    self.capacity_account.use(execution.quantity)
                    self.capacity_reserved[execution.order_id] -= execution.quantity
                    if self.capacity_account.available < sum(self.capacity_reserved.values()):
                        raise AssertionError("Capacity reservations exceeded delivered balance.")
            elif kind == "report":
                report: OrderReport = payload
                self.audit[-1].update({"order_id": report.order_id, "status": str(report.status)})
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
                        self.capacity_reserved.pop(report.order_id, None)
                        del self.local_orders[report.order_id]
                    else:
                        local.pending_new = False
                        local.reservation = self.risk.pending[report.order_id]
                        if not self.trading:
                            self.cancel_local(report.order_id)
            elif kind == "decision":
                self.decision()
            elif kind == "kill":
                self.killed = True
                self.stop()
            elif kind == "stop":
                self.stop()
            elif kind == "flatten":
                self.flatten()
            elif not self.custom_event(kind, payload):
                raise AssertionError(f"Unhandled event: {kind}")
            if (
                not self.trading
                and self.flat_time is None
                and not self.local_orders
                and not any(self.ledger.positions.values())
            ):
                self.flat_time = self.now
        self.before_finalize()
        if (
            c.capacity_policy != "none"
            and self.capacity_account.available != self.capacity_actual_balance
        ):
            raise AssertionError("Delivered and broker hedge balances did not reconcile.")
        self.record_mark_change()
        final = self.ledger.equity(self.marks())
        expected = (
            c.capital_cents
            + self.holding_pnl
            + self.execution_edge
            - self.ledger.fees
            - self.cash_cost
            - self.impact_cost
        )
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
        income_remainder = self.costs.accrued.get(
            "interest_income", Fraction(0)
        ) - self.costs.posted.get("interest_income", 0)
        net_remainder = self.costs.remaining() - 2 * income_remainder
        path = [float(c.capital_cents)] + [e["equity_cents"] for e in self.equity_log]
        metrics: dict[str, float | int] = {
            "net_pnl_cents": float(final - c.capital_cents),
            "holding_pnl_cents": float(self.holding_pnl),
            "execution_edge_cents": float(self.execution_edge),
            "fees_cents": self.ledger.fees,
            "financing_cost_cents": self.cash_cost,
            "interest_income_cents": self.costs.posted.get("interest_income", 0),
            "impact_cost_cents": self.impact_cost,
            "accrual_remainder_cents": float(net_remainder),
            "capital_opportunity_cost_cents": float(self.capital_cost),
            "economic_pnl_cents": float(
                final - c.capital_cents - self.capital_cost - net_remainder
            ),
            "capital_cent_seconds": float(self.capital_seconds),
            "two_sided_service_fraction": self.service_seconds
            / max(self.service_eligible_seconds, 1e-12),
            "obligation_breached": int(
                self.service_seconds + 1e-12 < c.quoting_obligation * self.service_eligible_seconds
            ),
            "unwind_pnl_cents": float(
                final - (self.stop_equity if self.stop_equity is not None else final)
            ),
            "exit_censored": int(any(self.ledger.positions.values())),
            "time_to_flat_ms": -1.0
            if self.flat_time is None
            else max(0.0, (self.flat_time - c.steps * self.world_dt) / STEP_NS),
            "maximum_drawdown_cents": maximum_drawdown(path),
            "peak_inventory": self.peak_inventory,
            "inventory_unit_seconds": self.inventory_seconds,
            "signed_inventory_unit_seconds": self.signed_inventory_seconds,
            "quoted_notional_cent_seconds": self.quoted_notional_seconds,
            "filled_units": sum(f["quantity"] for f in self.fill_log),
            "fills": len(self.fill_log),
            "messages": len(self.order_log),
            "risk_rejections": sum(self.rejections.values()),
            "residual_inventory": sum(abs(q) for q in self.ledger.positions.values()),
            "stale_final_marks": sum(
                self.exchange.snapshot(s, "mm" if c.external_valuation else None).mid is None
                for s, q in self.ledger.positions.items()
                if q
            ),
            "margin_calls": sum(r["kind"] == "margin_call" for r in self.audit),
            "kill_switch_triggered": int(self.killed),
            "maker_edge_cents": float(self.execution_parts["maker"]),
            "hedge_edge_cents": float(self.execution_parts["hedge"]),
            "exit_edge_cents": float(self.execution_parts["exit"]),
            "hedged_units": sum(f["quantity"] for f in self.fill_log if f["purpose"] == "hedge"),
            "exit_fees_cents": sum(f["fee_cents"] for f in self.fill_log if f["purpose"] == "exit"),
        }
        metrics.update(
            {
                "research_rejections": self.research_rejections,
                "liquidity_shocks": sum(t.shocks for t in self.recovery.values()),
                "liquidity_recoveries": sum(t.recoveries for t in self.recovery.values()),
            }
        )
        models = {
            "research": self.controls.record(),
            "forecasts": None if self.quoter.forecasts is None else self.quoter.forecasts.record(),
            "quoter": {
                "horizon": self.quoter.horizon,
                "risk_aversion": self.quoter.risk_aversion,
                "adaptive": self.quoter.adaptive,
                "latency_aware": self.quoter.latency_aware,
                "uncertainty_weight": self.quoter.uncertainty_weight,
                "typed_uncertainty": self.quoter.typed_uncertainty,
                "uniform_uncertainty": self.quoter.uniform_uncertainty,
                "inventory_horizon": self.quoter.inventory_horizon,
                "inventory_budget": self.quoter.inventory_budget,
                "max_distance": self.quoter.max_distance,
            },
        }
        return Result(
            c,
            metrics,
            self.equity_log,
            self.order_log,
            self.fill_log,
            self.audit,
            models,
            self.market_events,
            self.mark_history,
        )
