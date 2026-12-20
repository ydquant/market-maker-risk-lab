"""Options valuation, exercise cash flows and shared-book Greek controls.

Prices/Greeks use dollars and years. Exchange orders use premium cents as price
ticks; an option's tick value is its share multiplier in ledger cents.
"""

import math
from dataclasses import asdict, dataclass
from fractions import Fraction
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy.special import ndtr

from mmrl.accounting import CashLedger
from mmrl.core import Side
from mmrl.microstructure import LinearImpact
from mmrl.simulation import Config, Result, Simulation

YEAR_SECONDS = 31557600.0


@dataclass(frozen=True)
class Greeks:
    price: float
    delta: float
    gamma: float
    vega: float
    theta: float
    rho: float
    vanna: float = 0.0
    charm: float = 0.0


def black_scholes(
    spot: float,
    strike: float,
    years: float,
    volatility: float,
    rate: float = 0.0,
    dividend: float = 0.0,
    kind: str = "call",
) -> Greeks:
    if (
        kind not in {"call", "put"}
        or not np.isfinite([spot, strike, years, volatility, rate, dividend]).all()
        or min(spot, strike) <= 0
        or min(years, volatility) < 0
    ):
        raise ValueError("Invalid option inputs.")
    sign = 1 if kind == "call" else -1
    ds, dk = math.exp(-dividend * years), math.exp(-rate * years)
    spread = spot * ds - strike * dk
    if years == 0 or volatility == 0:
        active = 1.0 if sign * spread > 0 else 0.5 if spread == 0 else 0.0
        return Greeks(
            max(0.0, sign * spread),
            sign * ds * active,
            0,
            0,
            sign * (dividend * spot * ds - rate * strike * dk) * active,
            sign * strike * years * dk * active,
        )
    root = math.sqrt(years)
    d1 = (math.log(spot / strike) + (rate - dividend + volatility**2 / 2) * years) / (
        volatility * root
    )
    d2 = d1 - volatility * root
    pdf = math.exp(-(d1**2) / 2) / math.sqrt(2 * math.pi)
    n1, n2 = float(ndtr(sign * d1)), float(ndtr(sign * d2))
    price = sign * (spot * ds * n1 - strike * dk * n2)
    delta = sign * ds * n1
    gamma = ds * pdf / (spot * volatility * root)
    vega = spot * ds * pdf * root
    theta = -spot * ds * pdf * volatility / (2 * root) + sign * (
        dividend * spot * ds * n1 - rate * strike * dk * n2
    )
    rho = sign * strike * years * dk * n2
    vanna = -ds * pdf * d2 / volatility
    charm = dividend * delta - ds * pdf * (
        2 * (rate - dividend) * years - d2 * volatility * root
    ) / (2 * years * volatility * root)
    return Greeks(price, delta, gamma, vega, theta, rho, vanna, charm)


def american_price(
    spot: float,
    strike: float,
    years: float,
    volatility: float,
    rate: float = 0.0,
    dividend: float = 0.0,
    kind: str = "put",
    steps: int = 200,
) -> float:
    """CRR value with an early-exercise decision at each tree date."""
    black_scholes(spot, strike, years, volatility, rate, dividend, kind)
    if type(steps) is not int or steps < 1:
        raise ValueError("A binomial tree needs positive integer steps.")
    sign = 1 if kind == "call" else -1
    if years == 0:
        return max(0.0, sign * (spot - strike))
    if volatility == 0:
        return max(
            max(0.0, sign * (spot * math.exp((rate - dividend) * years * j / steps) - strike))
            * math.exp(-rate * years * j / steps)
            for j in range(steps + 1)
        )
    dt = years / steps
    up = math.exp(volatility * math.sqrt(dt))
    down = 1 / up
    probability = (math.exp((rate - dividend) * dt) - down) / (up - down)
    if not 0 <= probability <= 1:
        raise ValueError("Increase tree steps to obtain risk-neutral probabilities.")
    grid = spot * up ** np.arange(-steps, steps + 1, 2)
    values = np.maximum(0, sign * (grid - strike))
    for j in range(steps - 1, -1, -1):
        continuation = math.exp(-rate * dt) * (
            probability * values[1:] + (1 - probability) * values[:-1]
        )
        grid = spot * up ** np.arange(-j, j + 1, 2)
        values = np.maximum(continuation, np.maximum(0, sign * (grid - strike)))
    return float(values[0])


@dataclass(frozen=True)
class OptionContract:
    symbol: str
    strike: float
    expiry_seconds: float
    kind: str = "call"
    multiplier: int = 100
    settlement: str = "cash"

    def __post_init__(self) -> None:
        if (
            not self.symbol
            or not math.isfinite(self.strike + self.expiry_seconds)
            or self.strike <= 0
            or self.expiry_seconds < 0
            or self.kind not in {"call", "put"}
            or self.settlement not in {"cash", "physical"}
            or type(self.multiplier) is not int
            or self.multiplier < 1
        ):
            raise ValueError("Invalid option contract.")

    def greeks(self, spot: float, now_seconds: float, volatility: float) -> Greeks:
        return black_scholes(
            spot,
            self.strike,
            max(0, self.expiry_seconds - now_seconds) / YEAR_SECONDS,
            volatility,
            kind=self.kind,
        )


def exercise(
    ledger: CashLedger,
    contract: OptionContract,
    underlying: str,
    spot_cents: Fraction,
) -> int:
    """Exercise/assign every net ITM contract; a short position receives the opposite flow.

    This explicit operation can also be used for an American exercise decision.
    The caller owns exercise eligibility. It cannot run twice on a closed position.
    """
    q = ledger.positions.get(contract.symbol, 0)
    sign = 1 if contract.kind == "call" else -1
    strike_cents = Fraction(str(contract.strike)) * 100
    payoff = max(Fraction(0), sign * (spot_cents - strike_cents))
    if payoff and q:
        if contract.settlement == "cash":
            ledger.cash += q * contract.multiplier * payoff
        else:
            ledger.cash -= q * contract.multiplier * sign * strike_cents
            ledger.positions[underlying] = ledger.positions.get(underlying, 0) + (
                q * contract.multiplier * sign
            )
    ledger.positions[contract.symbol] = 0
    return q


def greek_box(
    positions: dict[str, int],
    pending: list[tuple[str, int, int]],
    sensitivities: dict[str, tuple[float, float, float]],
) -> NDArray[np.float64]:
    """Worst absolute delta/gamma/vega over all independent fill extremes."""
    centre = sum(
        (q * np.asarray(sensitivities[s]) for s, q in positions.items()), start=np.zeros(3)
    )
    lower, upper = centre.copy(), centre.copy()
    for symbol, side, quantity in pending:
        change = side * quantity * np.asarray(sensitivities[symbol])
        lower += np.minimum(change, 0)
        upper += np.maximum(change, 0)
    return np.asarray(np.maximum(abs(lower), abs(upper)), dtype=float)


@dataclass(frozen=True)
class OptionsSettings:
    volatility: float = 0.25
    volatility_of_volatility: float = 0.1
    hedge_policy: str = "joint"
    delta_limit: float = 500.0
    gamma_limit: float = 200.0
    vega_limit: float = 5000.0
    contract_limit: int = 5
    settle_at_end: bool = True

    def __post_init__(self) -> None:
        if (
            not np.isfinite(
                [
                    self.volatility,
                    self.volatility_of_volatility,
                    self.delta_limit,
                    self.gamma_limit,
                    self.vega_limit,
                ]
            ).all()
            or min(self.volatility, self.delta_limit, self.gamma_limit, self.vega_limit) <= 0
            or self.volatility_of_volatility < 0
            or type(self.contract_limit) is not int
            or self.contract_limit < 1
            or self.hedge_policy not in {"none", "delta", "joint"}
        ):
            raise ValueError("Invalid options model or risk limits.")


class OptionsSimulation(Simulation):
    """Reuse the delayed exchange, finite participants, ledgers and order manager."""

    def __init__(
        self,
        config: Config,
        contracts: tuple[OptionContract, ...],
        settings: OptionsSettings | None = None,
    ) -> None:
        self.settings = settings or OptionsSettings()
        self.contracts = {contract.symbol: contract for contract in contracts}
        if (
            not contracts
            or len(self.contracts) != len(contracts)
            or config.accounting != "cash"
            or config.hedge
            or config.initial_inventory
            or tuple(self.contracts) != config.symbols[1:]
            or config.tick_values != (1, *(c.multiplier for c in contracts))
        ):
            raise ValueError(
                "Options need cash accounting, one underlying and matching tick values."
            )
        super().__init__(config)
        for symbol in self.contracts:
            self.impact[symbol] = LinearImpact()
        self.spot = 100.0
        self.implied_volatility = self.settings.volatility
        self.option_rng = np.random.default_rng(config.seed + 60000)
        self.greek_rejections = 0
        self.settled: dict[str, Fraction] = {}
        self.greek_history: list[dict[str, Any]] = []

    def advance_fair_values(self, step: int, shock: Any) -> None:
        dt = self.world_dt / 1e9 / YEAR_SECONDS
        sigma = self.settings.volatility
        self.spot *= math.exp(-0.5 * sigma**2 * dt + sigma * math.sqrt(dt) * float(shock[0]))
        if step in self.config.news_steps:
            self.spot *= math.exp(self.news_rng.normal(0, self.config.news_jump_ticks / 10000))
        self.implied_volatility = max(
            0.05,
            min(
                1.0,
                self.implied_volatility
                + (
                    0.05 * (sigma - self.implied_volatility)
                    + self.settings.volatility_of_volatility
                    * math.sqrt(dt)
                    * self.option_rng.normal()
                ),
            ),
        )
        underlying = self.config.symbols[0]
        shift = self.impact[underlying].advance(self.now / 1e9) if self.config.impact_visible else 0
        effective_spot = self.spot + shift / 100
        self.impact_applied[underlying] = shift
        self.fundamental = np.array(
            [
                effective_spot * 100,
                *(
                    max(
                        1.0,
                        c.greeks(effective_spot, self.now / 1e9, self.implied_volatility).price
                        * 100,
                    )
                    for c in self.contracts.values()
                ),
            ]
        )

    def quoted_symbols(self) -> tuple[str, ...]:
        return tuple(self.contracts)

    def sensitivities(self) -> dict[str, tuple[float, float, float]]:
        underlying = self.config.symbols[0]
        mark = self.observed_marks.get(underlying, Fraction(10000))
        spot = float(mark) / 100
        return {
            underlying: (1.0, 0.0, 0.0),
            **{
                symbol: (g.delta * c.multiplier, g.gamma * c.multiplier, g.vega * c.multiplier)
                for symbol, c in self.contracts.items()
                for g in [c.greeks(spot, self.now / 1e9, self.settings.volatility)]
            },
        }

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
        if symbol in self.contracts:
            lo, hi = self.risk.extremes(symbol)
            if (
                max(
                    abs(lo - (quantity if side == Side.SELL else 0)),
                    abs(hi + (quantity if side == Side.BUY else 0)),
                )
                > self.settings.contract_limit
            ):
                self.greek_rejections += 1
                return False
        pending = [(o.symbol, int(o.side), o.remaining) for o in self.risk.pending.values()]
        sensitivities = self.sensitivities()
        old = greek_box(self.local_ledger.positions, pending, sensitivities)
        new = greek_box(
            self.local_ledger.positions, pending + [(symbol, int(side), quantity)], sensitivities
        )
        caps = np.array(
            [self.settings.delta_limit, self.settings.gamma_limit, self.settings.vega_limit]
        )
        if np.any((new > caps) & (new > old + 1e-10)):
            self.greek_rejections += 1
            return False
        return super().send(symbol, side, price, quantity, aggressive=aggressive, purpose=purpose)

    def desired(self, symbol: str) -> tuple[int, int, int, int] | None:
        if symbol == self.config.symbols[0]:
            return None
        return super().desired(symbol)

    def decision(self) -> None:
        super().decision()
        if not self.trading or self.settings.hedge_policy == "none":
            return
        sensitivities = self.sensitivities()
        vector = sum(
            (q * np.asarray(sensitivities[s]) for s, q in self.local_ledger.positions.items()),
            start=np.zeros(3),
        )
        self.greek_history.append(
            {
                "time": self.now,
                "delta": float(vector[0]),
                "gamma": float(vector[1]),
                "vega": float(vector[2]),
            }
        )
        if any(self.order_purposes.get(oid) == "hedge" for oid in self.local_orders):
            return
        underlying = self.config.symbols[0]
        hedge_option = next(iter(self.contracts))
        spot = float(self.observed_marks.get(underlying, Fraction(10000))) / 100
        seconds = self.world_dt / 1e9
        variance = (spot * self.settings.volatility) ** 2 * seconds / YEAR_SECONDS
        vol_variance = self.settings.volatility_of_volatility**2 * seconds / YEAR_SECONDS
        candidates = [0] if self.settings.hedge_policy == "delta" else [-1, 0, 1]
        best: tuple[float, int, int] | None = None
        for option_change in candidates:
            projected = vector + option_change * np.asarray(sensitivities[hedge_option])
            neutral = int(round(-projected[0]))
            for shares in {0, neutral}:
                residual = projected + np.array([shares, 0, 0])
                cost = abs(shares) * (self.fee_rate(underlying, False) + 1)
                cost += abs(option_change) * (
                    self.fee_rate(hedge_option, False) + self.tick_value(hedge_option)
                )
                penalty = (
                    self.config.risk_aversion
                    * 100
                    * (
                        variance * residual[0] ** 2 / 2
                        + vol_variance * residual[2] ** 2 / 2
                        + variance**2 * residual[1] ** 2 / 4
                    )
                )
                value = cost + penalty
                if self.settings.hedge_policy == "delta" and shares != neutral:
                    continue
                candidate = (value, shares, option_change)
                if best is None or candidate < best:
                    best = candidate
        assert best is not None
        for symbol, change in [(underlying, best[1]), (hedge_option, best[2])]:
            book = self.observed.get(symbol)
            if change and book is not None and book.mid is not None:
                side = Side.BUY if change > 0 else Side.SELL
                price = book.asks[-1][0] + 10 if change > 0 else max(1, book.bids[-1][0] - 10)
                self.send(symbol, side, price, abs(change), aggressive=True, purpose="hedge")

    def marks(self) -> dict[str, Fraction]:
        return {**super().marks(), **self.settled}

    def before_finalize(self) -> None:
        if not self.settings.settle_at_end:
            return
        spot = self.marks()[self.config.symbols[0]]
        for symbol, contract in self.contracts.items():
            if contract.expiry_seconds > self.now / 1e9:
                continue
            sign = 1 if contract.kind == "call" else -1
            payoff = max(Fraction(0), sign * (spot - Fraction(str(contract.strike)) * 100))
            q = self.ledger.positions.get(symbol, 0)
            self.holding_pnl += (
                q * (payoff - self.last_marks.get(symbol, payoff)) * contract.multiplier
            )
            self.audit.append(
                {
                    "time": self.now,
                    "kind": "settlement",
                    "symbol": symbol,
                    "position": q,
                    "payoff_per_contract_cents": float(payoff * contract.multiplier),
                    "settlement": contract.settlement,
                }
            )
            self.settled[symbol] = payoff
            self.last_marks[symbol] = payoff
            for account in [self.ledger, self.local_ledger, *self.participants.values()]:
                assert isinstance(account, CashLedger)
                exercise(account, contract, self.config.symbols[0], spot)

    def run(self) -> Result:
        result = super().run()
        result.metrics["greek_rejections"] = self.greek_rejections
        result.models["options"] = {
            "contracts": [asdict(c) for c in self.contracts.values()],
            "settings": asdict(self.settings),
        }
        result.models["greek_history"] = self.greek_history
        return result


def options_example(seed: int = 920000, steps: int = 120) -> OptionsSimulation:
    seconds = 300
    expiry = steps * seconds
    contracts = tuple(
        OptionContract(symbol, strike, expiry, kind)
        for symbol, strike, kind in [
            ("C100", 100.0, "call"),
            ("P100", 100.0, "put"),
            ("C102", 102.0, "call"),
            ("P98", 98.0, "put"),
        ]
    )
    config = Config(
        seed=seed,
        steps=steps,
        symbols=("U", *(c.symbol for c in contracts)),
        capital_cents=50_000_000,
        gross_limit_cents=20_000_000,
        inventory_limit=1000,
        order_size=1,
        policy="baseline",
        world_interval_ms=seconds * 1000,
        refresh_period_steps=1,
        quote_interval=1,
        tick_values=(1, 100, 100, 100, 100),
        fee_values=((0, 1), *((50, 100),) * 4),
        volatility=0.15,
        background_size=2,
        flow_probability=0.6,
        news_steps=(steps // 2,),
        news_jump_ticks=80,
    )
    return OptionsSimulation(config, contracts)
