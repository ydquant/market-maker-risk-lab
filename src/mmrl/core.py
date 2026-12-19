"""The few records shared by the exchange, ledger and strategy."""

from dataclasses import dataclass
from enum import IntEnum, StrEnum
from fractions import Fraction


class Side(IntEnum):
    BUY = 1
    SELL = -1


class Status(StrEnum):
    LIVE = "live"
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"
    EXPIRED = "expired"


@dataclass(frozen=True)
class Instrument:
    symbol: str
    tick_cents: int = 1

    def __post_init__(self) -> None:
        if not self.symbol or type(self.tick_cents) is not int or self.tick_cents <= 0:
            raise ValueError("An instrument needs a name and a positive integer tick value.")


@dataclass
class Order:
    order_id: str
    owner: str
    symbol: str
    side: Side
    price: int
    quantity: int
    remaining: int
    timestamp: int
    sequence: int
    status: Status = Status.LIVE


@dataclass(frozen=True)
class Fill:
    execution_id: str
    order_id: str
    owner: str
    symbol: str
    side: Side
    price: int
    quantity: int
    timestamp: int
    maker: bool

    def __post_init__(self) -> None:
        positive_int(self.price, "Fill price")
        positive_int(self.quantity, "Fill size")
        if not isinstance(self.side, Side) or type(self.timestamp) is not int or self.timestamp < 0:
            raise ValueError("A fill needs a valid side and a nonnegative integer timestamp.")
        if not all([self.execution_id, self.order_id, self.owner, self.symbol]):
            raise ValueError("Fill identifiers cannot be empty.")


@dataclass(frozen=True)
class Snapshot:
    symbol: str
    timestamp: int
    bids: tuple[tuple[int, int], ...]
    asks: tuple[tuple[int, int], ...]

    @property
    def mid(self) -> Fraction | None:
        if not self.bids or not self.asks:
            return None
        return Fraction(self.bids[0][0] + self.asks[0][0], 2)

    @property
    def imbalance(self) -> float:
        if not self.bids or not self.asks:
            return 0.0
        bid, ask = self.bids[0][1], self.asks[0][1]
        return (bid - ask) / (bid + ask)


@dataclass(frozen=True)
class OrderReport:
    order_id: str
    symbol: str
    side: Side
    price: int
    remaining: int
    status: Status
    exchange_time: int


def positive_int(value: int, name: str) -> None:
    if type(value) is not int or value <= 0:
        raise ValueError(f"{name} must be a positive integer.")
