"""Exact cash accounting; fractional cents are retained for midpoint marks."""

from dataclasses import dataclass, field
from fractions import Fraction

from mmrl.core import Fill, Instrument, Snapshot, positive_int


@dataclass
class CashLedger:
    cash: int | Fraction
    instruments: dict[str, Instrument]
    allow_short: bool = False
    positions: dict[str, int] = field(default_factory=dict)
    fees: int = 0
    fills: dict[str, tuple[Fill, int]] = field(default_factory=dict)

    def apply(self, fill: Fill, fee: int = 0) -> bool:
        previous = self.fills.get(fill.execution_id)
        if previous is not None:
            if previous != (fill, fee):
                raise ValueError("A repeated execution ID has different contents.")
            return False
        positive_int(fill.quantity, "Fill size")
        positive_int(fill.price, "Fill price")
        if type(fee) is not int:
            raise ValueError("Fees must be integer cents, including negative rebates.")
        inventory = self.positions.get(fill.symbol, 0) + fill.side * fill.quantity
        if inventory < 0 and not self.allow_short:
            raise ValueError("This account cannot borrow stock.")
        notional = fill.quantity * fill.price * self.instruments[fill.symbol].tick_cents
        self.cash -= int(fill.side) * notional + fee
        self.positions[fill.symbol] = inventory
        self.fees += fee
        self.fills[fill.execution_id] = fill, fee
        return True

    def equity(self, marks: dict[str, Fraction]) -> Fraction:
        value = Fraction(self.cash)
        for symbol, position in self.positions.items():
            if position:
                value += position * marks[symbol] * self.instruments[symbol].tick_cents
        return value


def liquidation_value(
    snapshot: Snapshot, position: int, tick_cents: int, fee_per_unit: int = 0
) -> tuple[int, int]:
    """Return signed cash from an immediate exit and the signed unfilled position."""
    levels = snapshot.bids if position > 0 else snapshot.asks
    remaining = abs(position)
    cash = 0
    direction = 1 if position >= 0 else -1
    for price, size in levels:
        quantity = min(remaining, size)
        cash += direction * quantity * price * tick_cents - quantity * fee_per_unit
        remaining -= quantity
        if not remaining:
            break
    return cash, direction * remaining


@dataclass
class FuturesLedger:
    """One futures contract, using signed cost basis and variation settlement."""

    cash: Fraction
    tick_cents: int
    position: int = 0
    basis: Fraction = Fraction(0)
    fees: int = 0

    def __post_init__(self) -> None:
        positive_int(self.tick_cents, "Futures tick value")

    def trade(self, signed_quantity: int, price: int, fee: int = 0) -> None:
        if type(signed_quantity) is not int or signed_quantity == 0:
            raise ValueError("A futures trade needs a nonzero integer quantity.")
        positive_int(price, "Price")
        if type(fee) is not int:
            raise ValueError("Futures fees must be integer cents.")
        old = self.position
        if old * signed_quantity < 0:
            closed = min(abs(old), abs(signed_quantity))
            self.cash += closed * (1 if old > 0 else -1) * (price - self.basis) * self.tick_cents
        new = old + signed_quantity
        if old == 0 or old * signed_quantity > 0:
            self.basis = (abs(old) * self.basis + abs(signed_quantity) * price) / abs(new)
        elif new == 0:
            self.basis = Fraction(0)
        elif old * new < 0:
            self.basis = Fraction(price)
        self.position = new
        self.cash -= fee
        self.fees += fee

    def equity(self, price: int) -> Fraction:
        return self.cash + self.position * (price - self.basis) * self.tick_cents

    def settle(self, price: int) -> None:
        self.cash = self.equity(price)
        self.basis = Fraction(price) if self.position else Fraction(0)


@dataclass
class FuturesAccount:
    cash: Fraction
    instruments: dict[str, Instrument]
    allow_short: bool = True
    positions: dict[str, int] = field(default_factory=dict)
    fees: int = 0
    fills: dict[str, tuple[Fill, int]] = field(default_factory=dict)
    books: dict[str, FuturesLedger] = field(default_factory=dict)

    def apply(self, fill: Fill, fee: int = 0) -> bool:
        if fill.execution_id in self.fills:
            if self.fills[fill.execution_id] != (fill, fee):
                raise ValueError("An execution ID was reused with different contents.")
            return False
        book = self.books.setdefault(
            fill.symbol, FuturesLedger(Fraction(0), self.instruments[fill.symbol].tick_cents)
        )
        previous = book.cash
        book.trade(int(fill.side) * fill.quantity, fill.price, fee)
        self.cash += book.cash - previous
        self.positions[fill.symbol] = book.position
        self.fees += fee
        self.fills[fill.execution_id] = fill, fee
        return True

    def equity(self, marks: dict[str, Fraction]) -> Fraction:
        return self.cash + sum(
            (
                book.position * (marks[symbol] - book.basis) * book.tick_cents
                for symbol, book in self.books.items()
                if book.position
            ),
            start=Fraction(0),
        )

    def settle(self, symbol: str, price: int) -> None:
        book = self.books[symbol]
        previous = book.cash
        book.settle(price)
        self.cash += book.cash - previous
