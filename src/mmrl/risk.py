"""Reservations survive until an exchange report says the order is finished."""

from dataclasses import dataclass
from fractions import Fraction

from mmrl.accounting import CashLedger
from mmrl.core import Side, positive_int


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
        self, ledger: CashLedger, limit: int, gross_limit: int, fee_per_unit: int = 0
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
        if max(abs(lo), abs(hi)) > self.limit:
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
        if cash_needed > self.ledger.cash:
            return "cash_unavailable"
        gross = Fraction(0)
        old_gross = Fraction(0)
        for symbol, instrument in self.ledger.instruments.items():
            mark = max(
                [marks.get(symbol, Fraction(0))]
                + [Fraction(o.price) for o in orders if o.symbol == symbol]
            )
            low, high = self.extremes(symbol, order)
            old_low, old_high = self.extremes(symbol)
            gross += max(abs(low), abs(high)) * mark * instrument.tick_cents
            old_gross += max(abs(old_low), abs(old_high)) * mark * instrument.tick_cents
        if gross > self.gross_limit and gross > old_gross:
            return "gross_limit"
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
