"""Lossless CSV normalization and atomic reconstruction of Databento-style MBO.

Trade/Fill records are informative. Only Add/Modify/Cancel/Clear change the book.
This profile is deliberately separate from the synthetic exchange's fill engine.
"""

import csv
import gzip
import hashlib
import re
from collections import Counter, OrderedDict
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from decimal import Decimal, DecimalException
from functools import lru_cache
from pathlib import Path
from typing import Any, TextIO

LAST, TOB, SNAPSHOT, MBP, BAD_RECV, BAD_BOOK = 128, 64, 32, 16, 8, 4
UNDEFINED = 9223372036854775807


@lru_cache(maxsize=4096)
def _utc_seconds(value: str) -> int:
    date = datetime.strptime(value, "%Y-%m-%dT%H:%M:%S").replace(tzinfo=UTC)
    delta = date - datetime(1970, 1, 1, tzinfo=UTC)
    return delta.days * 86400 + delta.seconds


def timestamp_ns(value: str | int) -> int:
    if isinstance(value, bool) or not isinstance(value, str | int):
        raise ValueError("Use an exact string or integer timestamp.")
    if isinstance(value, int) or value.isdecimal():
        result = int(value)
    else:
        match = re.fullmatch(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d{1,9}))?Z", value)
        if match is None:
            raise ValueError("Use integer nanoseconds or an exact UTC ISO timestamp.")
        result = _utc_seconds(match[1]) * 10**9 + int((match[2] or "").ljust(9, "0"))
    if result < 0:
        raise ValueError("Timestamps must be nonnegative.")
    return result


def price_ticks(value: str, tick_size: str, encoding: str = "decimal") -> int | None:
    try:
        tick = Decimal(tick_size)
        if not tick.is_finite() or tick <= 0 or encoding not in {"decimal", "fixed"}:
            raise ValueError("Use positive exact ticks and decimal/fixed encoding.")
        if value in {"", "null", "None"} or (encoding == "fixed" and value == str(UNDEFINED)):
            return None
        price = Decimal(value) / (10**9 if encoding == "fixed" else 1)
        units = price / tick
        if not units.is_finite() or units != units.to_integral_value():
            raise ValueError("Off-tick or nonfinite price.")
        return int(units)
    except DecimalException as error:
        raise ValueError("Invalid exact price/tick.") from error


def text_file(path: Path) -> TextIO:
    return gzip.open(path, "rt", newline="") if path.suffix == ".gz" else path.open(newline="")


def file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while data := stream.read(1024 * 1024):
            digest.update(data)
    return digest.hexdigest()


@dataclass(frozen=True)
class FeedSpec:
    symbol: str
    tick_size: str
    tick_value_cents: int
    price_encoding: str = "decimal"
    full_channel: bool = False
    evidence_kind: str = "user_supplied"
    instrument_id: str | None = None

    def __post_init__(self) -> None:
        price_ticks("", self.tick_size, self.price_encoding)
        if (
            not self.symbol
            or (self.instrument_id is not None and not self.instrument_id)
            or self.price_encoding not in {"decimal", "fixed"}
            or type(self.tick_value_cents) is not int
            or self.tick_value_cents <= 0
            or self.evidence_kind
            not in {"synthetic_fixture", "public_real_sample", "user_supplied"}
        ):
            raise ValueError("Invalid instrument/feed specification.")


@dataclass(frozen=True)
class FeedEvent:
    ordinal: int
    recv_ns: int
    event_ns: int
    instrument: str
    action: str
    side: str
    price: int | None
    size: int
    order_id: int
    sequence: int
    channel: int = 0
    flags: int = LAST

    def __post_init__(self) -> None:
        if (
            self.action not in {"A", "M", "C", "R", "T", "F", "N"}
            or self.side not in {"A", "B", "N"}
            or not self.instrument
            or any(
                type(x) is not int or x < 0
                for x in [
                    self.ordinal,
                    self.recv_ns,
                    self.event_ns,
                    self.size,
                    self.order_id,
                    self.sequence,
                    self.channel,
                    self.flags,
                ]
            )
            or (self.price is not None and type(self.price) is not int)
        ):
            raise ValueError("Invalid normalized event.")
        if self.action in {"A", "M", "C"} and (self.side == "N" or self.price is None):
            raise ValueError("Resting-order changes need a side and a price.")
        if self.action in {"A", "C", "T", "F"} and self.size < 1:
            raise ValueError("This action requires positive size.")


def read_mbo(path: Path, spec: FeedSpec) -> Iterator[FeedEvent]:
    """Preserve file order; never sort away a gap, tie or late timestamp."""
    with text_file(path) as stream:
        reader = csv.DictReader(stream)
        required = {
            "ts_recv",
            "ts_event",
            "instrument_id",
            "action",
            "side",
            "price",
            "size",
            "order_id",
            "flags",
            "sequence",
        }
        if not required <= set(reader.fieldnames or []):
            raise ValueError("Missing MBO columns.")
        if "symbol" not in (reader.fieldnames or []) and spec.instrument_id is None:
            raise ValueError("Resolve a symbol column or explicitly supply instrument_id.")
        for ordinal, row in enumerate(reader):
            if row.get("symbol", spec.symbol) != spec.symbol:
                continue
            if spec.instrument_id is not None and row["instrument_id"] != spec.instrument_id:
                continue
            yield FeedEvent(
                ordinal,
                timestamp_ns(row["ts_recv"]),
                timestamp_ns(row["ts_event"]),
                row["instrument_id"],
                row["action"],
                row["side"],
                price_ticks(row["price"], spec.tick_size, spec.price_encoding),
                int(row["size"]),
                int(row["order_id"]),
                int(row["sequence"]),
                int(row.get("channel_id", 0)),
                int(row["flags"]),
            )


@dataclass
class Resting:
    side: str
    price: int
    size: int
    priority: int


@dataclass(frozen=True)
class BookPoint:
    recv_ns: int
    event_ns: int
    sequence: int
    instrument: str
    bids: tuple[tuple[int, int], ...]
    asks: tuple[tuple[int, int], ...]
    orders: int
    snapshot: bool = False

    @property
    def mid(self) -> float | None:
        return None if not self.bids or not self.asks else (self.bids[0][0] + self.asks[0][0]) / 2

    @property
    def tradable(self) -> bool:
        return bool(self.bids and self.asks and self.bids[0][0] < self.asks[0][0])

    @property
    def imbalance(self) -> float:
        if not self.bids or not self.asks:
            return 0.0
        b, a = self.bids[0][1], self.asks[0][1]
        return (b - a) / (b + a)


@dataclass
class OrderBook:
    orders: dict[int, Resting] = field(default_factory=dict)
    levels: dict[str, dict[int, OrderedDict[int, int]]] = field(
        default_factory=lambda: {"B": {}, "A": {}}
    )
    totals: dict[str, dict[int, int]] = field(default_factory=lambda: {"B": {}, "A": {}})
    synchronized: bool = False

    def _remove(self, order_id: int) -> Resting:
        order = self.orders.pop(order_id)
        level = self.levels[order.side][order.price]
        del level[order_id]
        self.totals[order.side][order.price] -= order.size
        if not level:
            del self.levels[order.side][order.price]
            del self.totals[order.side][order.price]
        return order

    def _add(self, order_id: int, order: Resting) -> None:
        self.orders[order_id] = order
        self.levels[order.side].setdefault(order.price, OrderedDict())[order_id] = order.size
        self.totals[order.side][order.price] = (
            self.totals[order.side].get(order.price, 0) + order.size
        )

    def apply(self, event: FeedEvent) -> None:
        if event.flags & (TOB | MBP):
            raise ValueError("Aggregated messages cannot establish an individual-order book.")
        if event.action == "R":
            self.orders.clear()
            self.levels = {"B": {}, "A": {}}
            self.totals = {"B": {}, "A": {}}
            self.synchronized = True
            return
        if event.action in {"T", "F", "N"}:
            return
        if not self.synchronized:
            raise ValueError("A clear/snapshot start is required before reconstruction.")
        oid = event.order_id
        if event.action == "A":
            if oid in self.orders or event.size == 0:
                raise ValueError("Duplicate or empty Add.")
            assert event.price is not None
            self._add(oid, Resting(event.side, event.price, event.size, event.ordinal))
            return
        if oid not in self.orders:
            raise ValueError("Unknown resting order; feed continuity is unverified.")
        old = self.orders[oid]
        if old.side != event.side:
            raise ValueError("Order side changed without a replacement.")
        if event.action == "C":
            if old.price != event.price or event.size > old.size:
                raise ValueError("Cancellation price/quantity disagrees with the book.")
            remaining = old.size - event.size
            if not remaining:
                self._remove(oid)
            else:
                self.totals[old.side][old.price] -= event.size
                old.size = remaining
                self.levels[old.side][old.price][oid] = remaining
        elif event.action == "M":
            priority = old.priority
            if old.price != event.price or event.size > old.size:
                self._remove(oid)
                if event.size:
                    assert event.price is not None
                    self._add(oid, Resting(event.side, event.price, event.size, event.ordinal))
            elif event.size == 0:
                self._remove(oid)
            else:
                self.totals[old.side][old.price] += event.size - old.size
                old.size, old.priority = event.size, priority
                self.levels[old.side][old.price][oid] = event.size

    def point(self, event: FeedEvent, depth: int = 10) -> BookPoint:
        bids = tuple(
            (p, self.totals["B"][p]) for p in sorted(self.totals["B"], reverse=True)[:depth]
        )
        asks = tuple((p, self.totals["A"][p]) for p in sorted(self.totals["A"])[:depth])
        return BookPoint(
            event.recv_ns,
            event.event_ns,
            event.sequence,
            event.instrument,
            bids,
            asks,
            len(self.orders),
            bool(event.flags & SNAPSHOT),
        )

    def ahead(self, order_id: int) -> int:
        order = self.orders[order_id]
        total = 0
        for oid, size in self.levels[order.side][order.price].items():
            if oid == order_id:
                break
            total += size
        return total


@dataclass
class FeedAudit:
    counts: Counter[str] = field(default_factory=Counter)
    errors: list[dict[str, Any]] = field(default_factory=list)
    channel_sequences: dict[int, int] = field(default_factory=dict)
    last_recv: dict[str, int] = field(default_factory=dict)

    def check(self, event: FeedEvent, full_channel: bool) -> None:
        self.counts["records"] += 1
        self.counts[event.action] += 1
        if event.flags & BAD_RECV or event.recv_ns < event.event_ns:
            self.counts["unusable_capture_latency"] += 1
        if event.flags & BAD_BOOK:
            raise ValueError("Publisher marked an unrecoverable book gap.")
        previous = self.last_recv.get(event.instrument, event.recv_ns)
        if event.recv_ns < previous:
            raise ValueError("Receive time went backwards; source order is preserved.")
        self.last_recv[event.instrument] = event.recv_ns
        if not event.flags & SNAPSHOT:
            previous_seq = self.channel_sequences.get(event.channel, event.sequence)
            if event.sequence < previous_seq:
                raise ValueError("Unannounced source sequence reset.")
            if event.sequence > previous_seq + 1:
                self.counts["sequence_jumps"] += 1
                if full_channel:
                    raise ValueError("Missing full-channel source sequence.")
            self.channel_sequences[event.channel] = event.sequence

    def record(self, error: Exception, event: FeedEvent) -> None:
        self.counts["invalid_records"] += 1
        if len(self.errors) < 20:
            self.errors.append({"ordinal": event.ordinal, "message": str(error)})


def reconstruct(
    events: Iterator[FeedEvent],
    *,
    strict: bool = True,
    full_channel: bool = False,
    depth: int = 10,
    audit: FeedAudit | None = None,
) -> Iterator[tuple[BookPoint, tuple[FeedEvent, ...], OrderBook]]:
    """Publish only complete instrument events; bad segments wait for a fresh clear."""
    if depth < 1:
        raise ValueError("Depth must be positive.")
    state = audit if audit is not None else FeedAudit()
    books: dict[str, OrderBook] = {}
    pending: dict[str, list[FeedEvent]] = {}
    for event in events:
        book = books.setdefault(event.instrument, OrderBook())
        batch = pending.setdefault(event.instrument, [])
        try:
            if event.action == "R":
                batch.clear()
                state.channel_sequences.pop(event.channel, None)
                state.last_recv.pop(event.instrument, None)
            state.check(event, full_channel)
            book.apply(event)
        except ValueError as error:
            book.synchronized = False
            state.record(error, event)
            if strict:
                raise
        batch.append(event)
        if event.flags & LAST:
            if book.synchronized:
                point = book.point(event, depth)
                if not point.snapshot and any(e.action == "R" for e in batch):
                    point = replace(point, snapshot=True)
                yield point, tuple(batch), book
                state.counts["complete_events"] += 1
            batch.clear()
    if any(pending.values()):
        state.counts["incomplete_final_events"] += sum(bool(b) for b in pending.values())
        if strict:
            raise ValueError("Input ends inside an atomic event.")


def read_bbo(path: Path, spec: FeedSpec) -> Iterator[dict[str, Any]]:
    with text_file(path) as stream:
        reader = csv.DictReader(stream)
        if "symbol" not in (reader.fieldnames or []) and spec.instrument_id is None:
            raise ValueError("Resolve a symbol column or explicitly supply instrument_id.")
        for row in reader:
            if row.get("symbol", spec.symbol) != spec.symbol or row.get("action") == "T":
                continue
            if spec.instrument_id is not None and row["instrument_id"] != spec.instrument_id:
                continue
            if not int(row["flags"]) & LAST:
                continue

            def level(side: str, values: dict[str, str] = row) -> tuple[int | None, int]:
                return (
                    price_ticks(values[f"{side}_px_00"], spec.tick_size, spec.price_encoding),
                    int(values[f"{side}_sz_00"]),
                )

            yield dict(
                event_ns=timestamp_ns(row["ts_event"]),
                sequence=int(row["sequence"]),
                instrument=row["instrument_id"],
                bid=level("bid"),
                ask=level("ask"),
            )


def compare_bbo(points: Iterator[BookPoint], reference: Iterator[dict[str, Any]]) -> dict[str, Any]:
    """Join ordered event keys, retaining unmatched rows and every detected difference."""
    counts: Counter[str] = Counter()
    mismatches: list[dict[str, Any]] = []

    def ordered_reference() -> Iterator[dict[str, Any]]:
        previous: tuple[int, int] | None = None
        for item in reference:
            key = (item["event_ns"], item["sequence"])
            if previous is not None and key < previous:
                raise ValueError("BBO join requires ordered reference keys.")
            previous = key
            yield item

    ref = ordered_reference()
    current = next(ref, None)
    previous_key: tuple[int, int] | None = None
    for point in points:
        key = (point.event_ns, point.sequence)
        if previous_key is not None and key < previous_key:
            raise ValueError("BBO join requires ordered reconstruction keys.")
        previous_key = key
        while current is not None and (current["event_ns"], current["sequence"]) < key:
            counts["unmatched_reference"] += 1
            current = next(ref, None)
        if current is None or (current["event_ns"], current["sequence"]) != key:
            counts["unmatched_reconstruction"] += 1
            continue
        actual = (
            point.bids[0] if point.bids else (None, 0),
            point.asks[0] if point.asks else (None, 0),
        )
        expected = tuple(current[k] for k in ["bid", "ask"])
        counts["compared"] += 1
        if actual != expected or point.instrument != current["instrument"]:
            counts["mismatched"] += 1
            if len(mismatches) < 20:
                mismatches.append(dict(event_ns=point.event_ns, actual=actual, expected=expected))
        current = next(ref, None)
    counts["unmatched_reference"] += int(current is not None) + sum(1 for _ in ref)
    return {
        "counts": dict(counts),
        "examples": mismatches,
        "scope": "Matched visible direct-book records; unmatched coverage is reported.",
    }
