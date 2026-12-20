"""A reference FIFO exchange. All orders compete for the same finite volume."""

from collections import defaultdict
from itertools import groupby

from mmrl.core import Fill, Instrument, Order, Side, Snapshot, Status, positive_int


class Exchange:
    def __init__(self, instruments: list[Instrument], matching: str = "fifo") -> None:
        if matching not in {"fifo", "pro_rata"}:
            raise ValueError("Unknown matching rule.")
        self.matching = matching
        self.halted = False
        self.expired: set[str] = set()
        self.instruments = {i.symbol: i for i in instruments}
        if not instruments or len(self.instruments) != len(instruments):
            raise ValueError("Instrument names must be nonempty and unique.")
        self.orders: dict[str, Order] = {}
        self._active: dict[str, dict[str, Order]] = {i.symbol: {} for i in instruments}
        self._sequence = 0
        self._trade = 0
        self.time = 0

    def _clock(self, time: int) -> None:
        if type(time) is not int or time < self.time:
            raise ValueError("Exchange time cannot run backwards.")
        self.time = time

    def live(self, symbol: str, side: Side | None = None) -> list[Order]:
        if symbol not in self.instruments:
            raise ValueError(f"Unknown instrument: {symbol}")
        return [
            o
            for o in self._active[symbol].values()
            if o.status == Status.LIVE and (side is None or o.side == side)
        ]

    def snapshot(self, symbol: str, exclude_owner: str | None = None) -> Snapshot:
        levels: dict[Side, dict[int, int]] = {
            Side.BUY: defaultdict(int),
            Side.SELL: defaultdict(int),
        }
        for order in self.live(symbol):
            if order.owner == exclude_owner:
                continue
            levels[order.side][order.price] += order.remaining
        return Snapshot(
            symbol,
            self.time,
            tuple(sorted(levels[Side.BUY].items(), reverse=True)),
            tuple(sorted(levels[Side.SELL].items())),
        )

    def allocations(self, opposite: list[Order], incoming: Order) -> list[tuple[Order, int]]:
        if self.matching == "fifo":
            return [(order, order.remaining) for order in opposite]
        result = []
        available = incoming.remaining
        for price, orders in groupby(opposite, key=lambda order: order.price):
            if not available or incoming.side * (incoming.price - price) < 0:
                break
            level = list(orders)
            own = next((order for order in level if order.owner == incoming.owner), None)
            if own is not None:
                result.append((own, available))
                break
            total = sum(order.remaining for order in level)
            quantity = min(available, total)
            sizes = [quantity * order.remaining // total for order in level]
            remainder = quantity - sum(sizes)
            priority = sorted(
                range(len(level)),
                key=lambda i: (-(quantity * level[i].remaining % total), level[i].sequence),
            )
            for i in priority[:remainder]:
                sizes[i] += 1
            result.extend((order, size) for order, size in zip(level, sizes, strict=True) if size)
            available -= quantity
        return result

    def submit(
        self,
        order_id: str,
        owner: str,
        symbol: str,
        side: Side,
        price: int,
        quantity: int,
        time: int,
        *,
        post_only: bool = False,
        ioc: bool = False,
    ) -> tuple[Order, list[Fill]]:
        self._clock(time)
        positive_int(price, "Price")
        positive_int(quantity, "Quantity")
        if not isinstance(side, Side) or not owner or not order_id:
            raise ValueError("An order needs a valid side, owner and ID.")
        if order_id in self.orders:
            raise ValueError("Order IDs cannot be reused.")
        if post_only and ioc:
            raise ValueError("An order cannot be both post-only and IOC.")
        opposite = sorted(
            self.live(symbol, Side(-side)), key=lambda o: (int(side) * o.price, o.sequence)
        )
        self._sequence += 1
        order = Order(
            order_id, owner, symbol, side, price, quantity, quantity, time, self._sequence
        )
        self.orders[order_id] = order
        if (
            self.halted
            or symbol in self.expired
            or (post_only and opposite and side * (price - opposite[0].price) >= 0)
        ):
            order.status = Status.REJECTED
            return order, []
        fills = []
        for resting, allocated in self.allocations(opposite, order):
            if order.remaining == 0 or side * (price - resting.price) < 0:
                break
            # Cancel the incoming remainder rather than trade with ourselves.
            if resting.owner == owner:
                order.status = Status.CANCELLED
                break
            size = min(order.remaining, resting.remaining, allocated)
            self._trade += 1
            for matched, maker in [(resting, True), (order, False)]:
                fills.append(
                    Fill(
                        f"{self._trade}:{matched.order_id}",
                        matched.order_id,
                        matched.owner,
                        symbol,
                        matched.side,
                        resting.price,
                        size,
                        time,
                        maker,
                    )
                )
            order.remaining -= size
            resting.remaining -= size
            if resting.remaining == 0:
                resting.status = Status.FILLED
                self._active[symbol].pop(resting.order_id)
        if order.remaining == 0:
            order.status = Status.FILLED
        elif order.status == Status.LIVE and ioc:
            order.status = Status.EXPIRED
        if order.status == Status.LIVE:
            self._active[symbol][order_id] = order
        return order, fills

    def cancel(self, order_id: str, time: int) -> bool:
        self._clock(time)
        order = self.orders[order_id]
        if order.status != Status.LIVE:
            return False
        order.status = Status.CANCELLED
        self._active[order.symbol].pop(order_id)
        return True

    def reduce(self, order_id: str, remaining: int, time: int) -> None:
        """Our FIFO venue preserves priority for a pure size reduction."""
        self._clock(time)
        positive_int(remaining, "Remaining quantity")
        order = self.orders[order_id]
        if order.status != Status.LIVE or remaining > order.remaining:
            raise ValueError("Only live-order size reductions preserve priority.")
        order.remaining = remaining

    def ahead(self, order_id: str) -> int:
        if self.matching != "fifo":
            raise ValueError("FIFO queue volume is undefined under pro-rata allocation.")
        order = self.orders[order_id]
        return sum(
            o.remaining
            for o in self.live(order.symbol, order.side)
            if o.price == order.price and o.sequence < order.sequence
        )
