"""Reservations survive until an exchange report says the order is finished."""

from dataclasses import dataclass
from fractions import Fraction

import numpy as np
from numpy.typing import NDArray

from mmrl.accounting import CashLedger, FuturesAccount
from mmrl.core import Side, positive_int
from mmrl.portfolio import interval_factor_risk


@dataclass(frozen=True)
class Reservation:
    symbol: str
    side: Side
    price: int
    remaining: int

    def __post_init__(self) -> None:
        positive_int(self.price, "Reserved price")
        positive_int(self.remaining, "Reserved size")
        if not self.symbol or not isinstance(self.side, Side):
            raise ValueError("A reservation needs an instrument and a valid side.")


class RiskBook:
    def __init__(
        self,
        ledger: CashLedger | FuturesAccount,
        limit: int,
        gross_limit: int,
        fee_per_unit: int = 0,
    ) -> None:
        positive_int(limit, "Inventory limit")
        positive_int(gross_limit, "Gross limit")
        if type(fee_per_unit) is not int:
            raise ValueError("Reserved fees must be integer cents.")
        self.ledger = ledger
        self.limit = limit
        self.gross_limit = gross_limit
        self.fee_per_unit = fee_per_unit
        self.pending: dict[str, Reservation] = {}
        self.symbol_limits: dict[str, int] = {}
        self.factor_loadings: NDArray[np.float64] | None = None
        self.factor_limits: NDArray[np.float64] | None = None
        self.margin_per_unit: int = 0

    def extremes(self, symbol: str, extra: Reservation | None = None) -> tuple[int, int]:
        orders = list(self.pending.values()) + ([] if extra is None else [extra])
        position = self.ledger.positions.get(symbol, 0)
        buys = sum(o.remaining for o in orders if o.symbol == symbol and o.side == Side.BUY)
        sells = sum(o.remaining for o in orders if o.symbol == symbol and o.side == Side.SELL)
        return position - sells, position + buys

    def check(self, order: Reservation, marks: dict[str, Fraction]) -> str | None:
        if order.symbol not in self.ledger.instruments:
            return "invalid_order"
        lo, hi = self.extremes(order.symbol, order)
        cap = self.symbol_limits.get(order.symbol, self.limit)
        old_lo, old_hi = self.extremes(order.symbol)
        if max(abs(lo), abs(hi)) > cap and max(abs(lo), abs(hi)) > max(abs(old_lo), abs(old_hi)):
            return "inventory_limit"
        if not self.ledger.allow_short and lo < 0:
            return "stock_unavailable"
        orders = list(self.pending.values()) + [order]
        cash_needed = sum(
            o.remaining
            * (o.price * self.ledger.instruments[o.symbol].tick_cents + max(0, self.fee_per_unit))
            for o in orders
            if o.side == Side.BUY
        )
        if not isinstance(self.ledger, FuturesAccount) and cash_needed > self.ledger.cash:
            return "cash_unavailable"
        gross = Fraction(0)
        old_gross = Fraction(0)
        lower, upper = [], []
        old_lower, old_upper = [], []
        reserved_margin = 0
        old_margin = 0
        for symbol, instrument in self.ledger.instruments.items():
            mark = max(
                [marks.get(symbol, Fraction(0))]
                + [Fraction(o.price) for o in orders if o.symbol == symbol]
            )
            low, high = self.extremes(symbol, order)
            old_low, old_high = self.extremes(symbol)
            gross += max(abs(low), abs(high)) * mark * instrument.tick_cents
            old_gross += max(abs(old_low), abs(old_high)) * mark * instrument.tick_cents
            lower.append(float(low * mark * instrument.tick_cents))
            upper.append(float(high * mark * instrument.tick_cents))
            old_lower.append(float(old_low * mark * instrument.tick_cents))
            old_upper.append(float(old_high * mark * instrument.tick_cents))
            reserved_margin += max(abs(low), abs(high)) * self.margin_per_unit
            old_margin += max(abs(old_low), abs(old_high)) * self.margin_per_unit
        if gross > self.gross_limit and gross > old_gross:
            return "gross_limit"
        if (
            isinstance(self.ledger, FuturesAccount)
            and reserved_margin > self.ledger.equity(marks)
            and reserved_margin > old_margin
        ):
            return "margin_unavailable"
        if self.factor_loadings is not None and self.factor_limits is not None:
            proposed = interval_factor_risk(lower, upper, self.factor_loadings)
            previous = interval_factor_risk(old_lower, old_upper, self.factor_loadings)
            if np.any((proposed > self.factor_limits) & (proposed > previous)):
                return "factor_limit"
        return None

    def reserve(self, order_id: str, order: Reservation, marks: dict[str, Fraction]) -> str | None:
        if order_id in self.pending:
            raise ValueError("An order already has a reservation.")
        reason = self.check(order, marks)
        if reason is None:
            self.pending[order_id] = order
        return reason

    def reconcile(self, order_id: str, remaining: int) -> None:
        if type(remaining) is not int or remaining < 0:
            raise ValueError("Remaining quantity must be a nonnegative integer.")
        old = self.pending[order_id]
        if remaining > old.remaining:
            raise ValueError("An order report cannot increase reserved quantity.")
        if remaining == 0:
            del self.pending[order_id]
        else:
            self.pending[order_id] = Reservation(old.symbol, old.side, old.price, remaining)
