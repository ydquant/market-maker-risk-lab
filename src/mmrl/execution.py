"""Bounded historical FIFO scenarios and validation of independent own reports.

Historical orders never see our quote. These scenarios assume no market response;
their marked P&L is not evidence that an actual venue would execute those orders.
"""

import heapq
import math
from bisect import bisect_right
from collections import Counter
from dataclasses import asdict, dataclass, field
from fractions import Fraction
from typing import Any

from mmrl.accounting import FuturesAccount
from mmrl.core import Fill, Instrument, Side
from mmrl.empirical import vector
from mmrl.feed import BookPoint, FeedEvent, OrderBook
from mmrl.forecasting import FittedModel


def return_signals(points: list[BookPoint], model: FittedModel) -> list[tuple[int, float, float]]:
    output = []
    previous = None
    variance = 0.0
    for p in points:
        if not p.tradable or p.mid is None:
            continue
        if previous is not None and previous.mid is not None:
            dt = (p.recv_ns - previous.recv_ns) / 1e9
            if dt > 0:
                weight = -math.expm1(-dt / 0.05)
                variance = (1 - weight) * variance + weight * (p.mid - previous.mid) ** 2 / dt
        if p.recv_ns >= model.cutoff:
            prediction = float(
                model.predict(vector(p, "B", p.bids[0][0], p.bids[0][1], variance))[0]
            )
            output.append((p.recv_ns, p.mid, prediction))
        previous = p
    return output


@dataclass(frozen=True)
class ReplaySettings:
    symbol: str
    tick_value_cents: int
    start_ns: int
    end_ns: int
    decision_ns: int = 1_000_000_000
    gateway_ns: int = 1_000_000
    report_ns: int = 1_000_000
    forecast_horizon_ns: int = 1_000_000_000
    inventory_limit: int = 2
    maker_fee_cents: int = 100
    capital_cents: int = 10_000_000
    margin_per_unit_cents: int = 500_000
    quote_stop_ns: int | None = None

    def __post_init__(self) -> None:
        if (
            not self.symbol
            or any(
                type(v) is not int
                for k, v in asdict(self).items()
                if k != "symbol" and v is not None
            )
            or (
                self.quote_stop_ns is not None
                and not self.start_ns <= self.quote_stop_ns < self.end_ns
            )
            or self.end_ns <= self.start_ns
            or self.start_ns < 0
            or min(
                self.tick_value_cents,
                self.decision_ns,
                self.forecast_horizon_ns,
                self.inventory_limit,
                self.capital_cents,
                self.margin_per_unit_cents,
            )
            <= 0
            or min(self.gateway_ns, self.report_ns, self.maker_fee_cents) < 0
        ):
            raise ValueError("Invalid historical replay settings.")


@dataclass
class VirtualQuote:
    order_id: int
    side: str
    price: int
    local_remaining: int = 1
    actual_remaining: int = 1
    actual_status: str = "new"
    cancel_pending: bool = False
    fill_record: Fill | None = None
    ahead: dict[int, int] = field(default_factory=dict)
    intent_ns: int = 0


class PassiveReplay:
    """One bid/ask, delayed reservations and explicit alternative FIFO fill rules."""

    def __init__(
        self,
        settings: ReplaySettings,
        mode: str = "trade_through",
        signal_scale: float = 0,
        signals: list[tuple[int, float, float]] | None = None,
    ):
        if mode not in {"trade_through", "visible_queue"} or not 0 <= signal_scale <= 1:
            raise ValueError("Choose a declared fill scenario and bounded signal weight.")
        self.settings = settings
        self.mode = mode
        self.signal_scale = signal_scale
        self.signals = signals or []
        if any(b[0] <= a[0] for a, b in zip(self.signals, self.signals[1:], strict=False)):
            raise ValueError("Signals must have increasing availability times.")
        self.signal_times = [s[0] for s in self.signals]
        instrument = Instrument(settings.symbol, settings.tick_value_cents)
        self.account = FuturesAccount(
            Fraction(settings.capital_cents), {settings.symbol: instrument}
        )
        self.local_account = FuturesAccount(
            Fraction(settings.capital_cents), {settings.symbol: instrument}
        )
        self.local_position = 0
        self.quotes: dict[int, VirtualQuote] = {}
        self.actions: list[tuple[int, int, str, int]] = []
        self.reports: list[tuple[int, int, str, int]] = []
        self.sequence = 0
        self.order_sequence = 0
        self.peak_equity = 0.0
        self.drawdown = 0.0
        self.last_equity_sample = 0
        self.last_report = 0
        self.next_decision = settings.start_ns
        self.fills: list[dict[str, Any]] = []
        self.equity: list[tuple[int, float]] = []
        self.counters: Counter[str] = Counter()
        self.edge = Fraction(0)
        self.signed_cost = 0
        self.previous: BookPoint | None = None
        self.inventory_time = 0.0

    def schedule(self, now: int, kind: str, order: int) -> None:
        self.sequence += 1
        heapq.heappush(self.actions, (now, self.sequence, kind, order))

    def report(self, now: int, kind: str, order: int) -> None:
        self.sequence += 1
        due = max(now + self.settings.report_ns, self.last_report + 1)
        self.last_report = due
        heapq.heappush(self.reports, (due, self.sequence, kind, order))

    def bounds(self) -> tuple[int, int]:
        buy = sum(q.local_remaining for q in self.quotes.values() if q.side == "B")
        sell = sum(q.local_remaining for q in self.quotes.values() if q.side == "A")
        return self.local_position - sell, self.local_position + buy

    def cancel(self, quote: VirtualQuote, now: int) -> None:
        if quote.local_remaining and not quote.cancel_pending:
            quote.cancel_pending = True
            self.schedule(now + self.settings.gateway_ns, "cancel", quote.order_id)

    def deliver(self, now: int) -> None:
        while self.reports and self.reports[0][0] <= now:
            _, _, kind, order = heapq.heappop(self.reports)
            quote = self.quotes.get(order)
            if quote is None:
                continue
            if kind == "fill":
                assert quote.fill_record is not None
                self.local_account.apply(quote.fill_record, self.settings.maker_fee_cents)
                self.local_position += 1 if quote.side == "B" else -1
                quote.local_remaining -= 1
            elif kind in {"cancel", "reject"}:
                quote.local_remaining = 0
            elif kind == "cancel_reject":
                quote.cancel_pending = False
            if quote.local_remaining == 0:
                del self.quotes[order]

    def fill(self, quote: VirtualQuote, point: BookPoint) -> None:
        sign = 1 if quote.side == "B" else -1
        quote.actual_remaining = 0
        quote.actual_status = "filled"
        self.counters["fills"] += 1
        identifier = f"virtual-{self.counters['fills']}"
        fill = Fill(
            identifier,
            str(quote.order_id),
            "counterfactual",
            self.settings.symbol,
            Side(sign),
            quote.price,
            1,
            point.recv_ns,
            True,
        )
        self.account.apply(fill, self.settings.maker_fee_cents)
        quote.fill_record = fill
        self.signed_cost += (
            sign * quote.price * self.settings.tick_value_cents + self.settings.maker_fee_cents
        )
        if point.mid is not None:
            self.edge += (
                sign * (Fraction(str(point.mid)) - quote.price) * self.settings.tick_value_cents
            )
        self.fills.append(dict(time_ns=point.recv_ns, side=sign, price=quote.price, quantity=1))
        self.report(point.recv_ns, "fill", quote.order_id)
        assert (
            abs(self.account.positions.get(self.settings.symbol, 0))
            <= self.settings.inventory_limit
        )

    def prices(self, point: BookPoint, now: int) -> list[tuple[str, int]]:
        """Legacy price rule; alternate controllers share all execution/accounting code."""
        centre = point.mid
        if centre is None:
            return []
        if self.signal_scale:
            index = bisect_right(self.signal_times, now) - 1
            if index >= 0 and now < self.signals[index][0] + self.settings.forecast_horizon_ns:
                _, old_mid, predicted = self.signals[index]
                centre += self.signal_scale * max(-2, min(2, old_mid + predicted - centre))
        centre -= 0.15 * self.local_position
        return [("B", math.floor(centre - 1)), ("A", math.ceil(centre + 1))]

    def update(self, point: BookPoint, batch: tuple[FeedEvent, ...], book: OrderBook) -> None:
        now = point.recv_ns
        if now < self.settings.start_ns or now >= self.settings.end_ns:
            return
        self.deliver(now)
        if point.snapshot and self.quotes:
            raise ValueError("An active replay cannot bridge a book reset.")
        if self.previous is not None:
            self.inventory_time += (
                (now - self.previous.recv_ns)
                / 1e9
                * abs(self.account.positions.get(self.settings.symbol, 0))
            )
        # Fills precede same-boundary cancellation; new quotes join after this event.
        for quote in list(self.quotes.values()):
            if quote.actual_status != "live" or not quote.actual_remaining:
                continue
            aggressor = "A" if quote.side == "B" else "B"
            through = any(
                e.action == "T"
                and e.side == aggressor
                and e.price is not None
                and (e.price < quote.price if quote.side == "B" else e.price > quote.price)
                for e in batch
            )
            queue_fill = False
            last_trade_side = "N"
            for e in batch:
                if e.action == "T":
                    last_trade_side = e.side
                if e.action == "M" and e.order_id in quote.ahead:
                    if e.price != quote.price or e.size > quote.ahead[e.order_id]:
                        del quote.ahead[e.order_id]
                    else:
                        quote.ahead[e.order_id] = e.size
                if (
                    e.action == "F"
                    and last_trade_side == aggressor
                    and e.side == quote.side
                    and e.price == quote.price
                    and e.order_id not in quote.ahead
                ):
                    queue_fill = True
                if e.action == "C" and e.order_id in quote.ahead:
                    quote.ahead[e.order_id] = max(0, quote.ahead[e.order_id] - e.size)
            quote.ahead = {i: q for i, q in quote.ahead.items() if q > 0}
            if through or (self.mode == "visible_queue" and queue_fill and not quote.ahead):
                self.fill(quote, point)
        while self.actions and self.actions[0][0] <= now:
            _, _, kind, order = heapq.heappop(self.actions)
            pending_quote = self.quotes.get(order)
            if pending_quote is None:
                continue
            quote = pending_quote
            if kind == "cancel":
                if quote.actual_status == "live":
                    quote.actual_status = "cancelled"
                    quote.actual_remaining = 0
                    self.report(now, "cancel", order)
                elif quote.actual_status == "new":
                    self.report(now, "cancel_reject", order)
            elif kind == "new":
                crossing = (
                    point.asks and quote.side == "B" and quote.price >= point.asks[0][0]
                ) or (point.bids and quote.side == "A" and quote.price <= point.bids[0][0])
                if not point.tradable or crossing:
                    quote.actual_status = "rejected"
                    quote.actual_remaining = 0
                    self.report(now, "reject", order)
                else:
                    quote.actual_status = "live"
                    quote.ahead = dict(book.levels[quote.side].get(quote.price, {}))
                    self.report(now, "ack", order)
        stopping = self.settings.quote_stop_ns is not None and now >= self.settings.quote_stop_ns
        if stopping:
            for quote in self.quotes.values():
                self.cancel(quote, now)
        if now >= self.next_decision:
            self.next_decision = now + self.settings.decision_ns
            if point.tradable and not point.snapshot and not stopping:
                for side, price in self.prices(point, now):
                    present = [
                        q for q in self.quotes.values() if q.side == side and q.local_remaining
                    ]
                    if present:
                        for q in present:
                            if q.price != price:
                                self.cancel(q, now)
                        continue
                    lo, hi = self.bounds()
                    delivered_mid = point.mid
                    assert delivered_mid is not None
                    allowed = (
                        hi + 1 <= self.settings.inventory_limit
                        if side == "B"
                        else lo - 1 >= -self.settings.inventory_limit
                    )
                    marked = self.local_account.equity(
                        {self.settings.symbol: Fraction(str(point.mid))}
                    )
                    # Do not credit unreported favourable fills. Reserve every adverse
                    # pending execution at the currently delivered mark, including fees.
                    pending_cost = sum(
                        max(
                            0.0,
                            (1 if q.side == "B" else -1)
                            * (q.price - delivered_mid)
                            * self.settings.tick_value_cents
                            + self.settings.maker_fee_cents,
                        )
                        * q.local_remaining
                        for q in self.quotes.values()
                    )
                    new_cost = max(
                        0.0,
                        (1 if side == "B" else -1)
                        * (price - delivered_mid)
                        * self.settings.tick_value_cents
                        + self.settings.maker_fee_cents,
                    )
                    required = (
                        max(abs(lo - (side == "A")), abs(hi + (side == "B")))
                        * self.settings.margin_per_unit_cents
                    )
                    if not allowed or required + pending_cost + new_cost > marked or price <= 0:
                        self.counters["risk_rejections"] += 1
                        continue
                    self.order_sequence += 1
                    order = self.order_sequence
                    self.quotes[order] = VirtualQuote(order, side, price, intent_ns=now)
                    self.schedule(now + self.settings.gateway_ns, "new", order)
                    self.counters["new_intents"] += 1
            else:
                for q in self.quotes.values():
                    self.cancel(q, now)
        if point.mid is not None:
            value = float(
                self.account.equity({self.settings.symbol: Fraction(str(point.mid))})
                - self.settings.capital_cents
            )
            self.peak_equity = max(self.peak_equity, value)
            self.drawdown = max(self.drawdown, self.peak_equity - value)
            if now - self.last_equity_sample >= self.settings.decision_ns:
                self.equity.append((now, value))
                self.last_equity_sample = now
        self.previous = point

    def finish(self) -> dict[str, Any]:
        if self.previous is None or self.previous.mid is None:
            raise ValueError("No valid replay observations inside the evaluation window.")
        final = self.previous
        assert final.mid is not None
        position = self.account.positions.get(self.settings.symbol, 0)
        pnl = float(
            self.account.equity({self.settings.symbol: Fraction(str(final.mid))})
            - self.settings.capital_cents
        )
        oracle = -self.signed_cost + position * final.mid * self.settings.tick_value_cents
        if abs(pnl - oracle) > 1e-8:
            raise AssertionError("Independent signed-trade P&L failed to reconcile.")
        return dict(
            marked_pnl_cents=pnl,
            fees_cents=self.account.fees,
            execution_edge_cents=float(self.edge),
            holding_pnl_cents=pnl - float(self.edge) + self.account.fees,
            filled_units=len(self.fills),
            residual_inventory=position,
            live_order_liability=sum(
                q.actual_remaining
                for q in self.quotes.values()
                if q.actual_status in {"new", "live"}
            ),
            maximum_drawdown_cents=self.drawdown,
            inventory_unit_seconds=self.inventory_time,
            counters=dict(self.counters),
            assumption="FIFO/no-impact replay; event-boundary latency; marked residuals remain.",
            mode=self.mode,
            signal_scale=self.signal_scale,
        )


def validate_own_reports(rows: list[dict[str, Any]], *, inventory_limit: int = 2) -> dict[str, Any]:
    """Validate explicitly supplied broker-order reports without sending any orders."""
    if inventory_limit < 1:
        raise ValueError("Inventory limit must be positive.")
    orders: dict[str, dict[str, Any]] = {}
    executions: dict[str, dict[str, Any]] = {}
    positions: Counter[str] = Counter()
    latencies = []
    cancel_latencies = []
    previous = -1
    for row in rows:
        time = row["recv_ns"]
        if type(time) is not int or time < 0:
            raise ValueError("Report times must be integer nanoseconds.")
        kind = row["kind"]
        oid = str(row["order_id"])
        if not oid or time < previous:
            raise ValueError("Own reports must preserve receive order.")
        previous = time
        if kind == "send":
            if (
                oid in orders
                or type(row["side"]) is not int
                or row["side"] not in {-1, 1}
                or type(row["quantity"]) is not int
                or row["quantity"] < 1
                or not row["symbol"]
            ):
                raise ValueError("Duplicate/invalid new order.")
            symbol = str(row["symbol"])
            side = int(row["side"])
            quantity = int(row["quantity"])
            lo = positions[symbol] - sum(
                o["remaining"] for o in orders.values() if o["symbol"] == symbol and o["side"] == -1
            )
            hi = positions[symbol] + sum(
                o["remaining"] for o in orders.values() if o["symbol"] == symbol and o["side"] == 1
            )
            if (hi + quantity if side == 1 else -lo + quantity) > inventory_limit:
                raise ValueError("Pending order risk exceeds the configured position limit.")
            orders[oid] = dict(
                symbol=symbol, side=side, remaining=quantity, sent=time, cancel=None, terminal=False
            )
            continue
        if oid not in orders:
            raise ValueError("Report references an unknown order.")
        order = orders[oid]
        if kind == "fill":
            eid = str(row["execution_id"])
            identity = {k: row[k] for k in ["order_id", "execution_id", "quantity", "price"]}
            if not eid or type(row["quantity"]) is not int or type(row["price"]) is not int:
                raise ValueError("Executions need an ID and integer quantity/price ticks.")
            if eid in executions:
                if executions[eid] != identity:
                    raise ValueError("Conflicting duplicate execution.")
                continue
            quantity = int(row["quantity"])
            if order["terminal"] or not 1 <= quantity <= order["remaining"]:
                raise ValueError("Fill exceeds outstanding liability.")
            order["remaining"] -= quantity
            positions[order["symbol"]] += order["side"] * quantity
            order["terminal"] = order["remaining"] == 0
            executions[eid] = identity
        elif kind == "ack":
            latencies.append(time - order["sent"])
        elif kind == "cancel_request":
            order["cancel"] = time
        elif kind == "cancel_ack":
            if order["cancel"] is None:
                raise ValueError("Unrequested cancellation acknowledgement.")
            cancel_latencies.append(time - order["cancel"])
            order["remaining"] = 0
            order["terminal"] = True
        elif kind == "cancel_reject":
            if order["cancel"] is None:
                raise ValueError("Unrequested cancellation rejection.")
            order["cancel"] = None
        elif kind == "reject":
            order["remaining"] = 0
            order["terminal"] = True
        else:
            raise ValueError("Unknown own-report kind.")
    return dict(
        order_count=len(orders),
        unique_fills=len(executions),
        positions=dict(positions),
        outstanding_units=sum(o["remaining"] for o in orders.values()),
        acknowledgement_roundtrip_ns=latencies,
        cancel_roundtrip_ns=cancel_latencies,
        boundary="Own-report validation; fill calibration needs separately recorded predictions.",
    )
