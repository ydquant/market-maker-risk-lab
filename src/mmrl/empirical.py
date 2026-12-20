"""Chronological observational labels, event-rate calibration and fidelity tests."""

import heapq
import math
from bisect import bisect_right
from collections import Counter
from collections.abc import Iterator
from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np

from mmrl.benchmarks import compare_distributions, sequence_statistics
from mmrl.feed import (
    BAD_RECV,
    LAST,
    SNAPSHOT,
    BookPoint,
    FeedAudit,
    FeedEvent,
    OrderBook,
    reconstruct,
)
from mmrl.forecasting import fit_model

DEPTH_BINS = (20, 50, 100, 250, 1000)


def depth_bin(point: BookPoint) -> int:
    size = sum(level[0][1] for level in [point.bids, point.asks] if level)
    return bisect_right(DEPTH_BINS, size)


def vector(point: BookPoint, side: str, price: int, ahead: int, variance: float) -> list[float]:
    if not point.tradable or point.mid is None:
        raise ValueError("Features require a complete continuous two-sided book.")
    sign = 1 if side == "B" else -1
    return [
        point.imbalance,
        point.asks[0][0] - point.bids[0][0],
        sign,
        sign * (point.mid - price),
        math.log1p(ahead),
        math.sqrt(max(0, variance)),
        0.0,
    ]


@dataclass
class RateWindow:
    exposure_seconds: dict[int, float] = field(default_factory=dict)
    counts: dict[int, Counter[str]] = field(default_factory=dict)
    sizes: dict[str, Counter[int]] = field(default_factory=dict)
    sides: dict[str, Counter[str]] = field(default_factory=dict)
    offsets: dict[str, Counter[int]] = field(default_factory=dict)

    def observe(self, point: BookPoint, batch: tuple[FeedEvent, ...], depth: int) -> None:
        bucket = depth_bin(point)
        execution_credit: Counter[int] = Counter()
        for e in batch:
            if e.action == "F":
                execution_credit[e.order_id] += e.size
        for e in batch:
            if e.flags & SNAPSHOT or e.side == "N" or e.price is None:
                continue
            kind, size = e.action, e.size
            if kind == "C":
                size -= min(size, execution_credit[e.order_id])
                execution_credit[e.order_id] = max(0, execution_credit[e.order_id] - e.size)
                if size == 0:
                    continue
            if kind not in {"A", "C", "M", "T"} or size <= 0:
                continue
            levels = point.bids if e.side == "B" else point.asks
            if kind == "T":
                levels = point.asks if e.side == "B" else point.bids
            if not levels:
                continue
            offset = (levels[0][0] - e.price) * (1 if e.side == "B" else -1)
            if kind == "T":
                offset = -offset
            if abs(offset) >= depth:
                continue
            self.counts.setdefault(bucket, Counter())[kind] += 1
            self.sizes.setdefault(kind, Counter())[size] += 1
            self.sides.setdefault(kind, Counter())[e.side] += 1
            self.offsets.setdefault(kind, Counter())[offset] += 1

    def record(self) -> dict[str, Any]:
        return {
            "exposure_seconds": dict(self.exposure_seconds),
            "counts": {str(k): dict(v) for k, v in self.counts.items()},
            "sizes": {k: dict(v) for k, v in self.sizes.items()},
            "sides": {k: dict(v) for k, v in self.sides.items()},
            "offsets": {k: dict(v) for k, v in self.offsets.items()},
        }


@dataclass
class MarketDataset:
    points: list[BookPoint]
    probes: list[dict[str, Any]]
    windows: list[RateWindow]
    audit: FeedAudit
    capture_delay_ns: list[int]
    clock_ns: int
    boundaries: tuple[int, ...]


def collect_market(
    events: Iterator[FeedEvent],
    boundaries: tuple[int, ...],
    *,
    sample_ns: int = 1_000_000_000,
    probe_stride: int = 50,
    horizon_ns: int = 100_000_000,
    depth: int = 10,
    full_channel: bool = False,
    max_silence_ns: int = 30_000_000_000,
) -> MarketDataset:
    if (
        sample_ns < 1
        or probe_stride < 1
        or horizon_ns < 1
        or max_silence_ns < 1
        or tuple(sorted(set(boundaries))) != boundaries
    ):
        raise ValueError("Use positive sampling/label intervals and increasing fold boundaries.")
    audit = FeedAudit()
    windows = [RateWindow() for _ in range(len(boundaries) + 1)]
    points: list[BookPoint] = []
    probes: list[dict[str, Any]] = []
    active: dict[int, dict[str, Any]] = {}
    heap: list[tuple[int, int]] = []
    previous: BookPoint | None = None
    variance, adds, next_sample, last_clock = 0.0, 0, None, 0
    capture_delay: list[int] = []
    delay_rng = np.random.default_rng(42)
    delay_count = 0
    invalid_seen = 0
    instrument: str | None = None
    for point, batch, book in reconstruct(
        events, strict=False, full_channel=full_channel, depth=depth, audit=audit
    ):
        now = point.recv_ns
        if instrument is not None and instrument != point.instrument:
            raise ValueError("Collect one resolved instrument at a time.")
        instrument = point.instrument
        last_clock = max(last_clock, now)
        if point.snapshot:
            audit.counts["snapshot_censored_probes"] += len(active)
            active.clear()
            heap.clear()
            previous = None
            next_sample = None
            variance = 0.0
        if audit.counts["invalid_records"] != invalid_seen:
            audit.counts["gap_censored_probes"] += len(active)
            active.clear()
            heap.clear()
            previous = None
            invalid_seen = audit.counts["invalid_records"]
            next_sample = None
        if previous is not None and now - previous.recv_ns > max_silence_ns:
            audit.counts["silence_censored_probes"] += len(active)
            audit.counts["silence_segments"] += 1
            active.clear()
            heap.clear()
            previous = None
            next_sample = None
            variance = 0.0
        if previous is not None:
            # Mature labels at an as-of mark, before consuming this event's future move.
            while heap and heap[0][0] < now:
                deadline, oid = heapq.heappop(heap)
                item = active.get(oid)
                if item is not None and item["end"] == deadline:
                    active.pop(oid)
                    item["target"] = int(item["filled"])
                    if (
                        item["fill_price"] is not None
                        and previous.tradable
                        and previous.mid is not None
                    ):
                        sign = item["features"][2]
                        item["markout_ticks"] = sign * (previous.mid - item["fill_price"])
                    else:
                        item["markout_ticks"] = None
                    probes.append(item)
            if previous.tradable and not previous.snapshot and now > previous.recv_ns:
                # Split exposure exactly at fold boundaries; no future fold enters training.
                left = previous.recv_ns
                for right in [b for b in boundaries if left < b < now] + [now]:
                    exposure = windows[bisect_right(boundaries, left)].exposure_seconds
                    bucket = depth_bin(previous)
                    exposure[bucket] = exposure.get(bucket, 0) + (right - left) / 1e9
                    left = right
                if previous.mid is not None and point.mid is not None:
                    dt = (now - previous.recv_ns) / 1e9
                    weight = -math.expm1(-dt / 0.05)
                    variance = (1 - weight) * variance + weight * (
                        point.mid - previous.mid
                    ) ** 2 / dt
            if previous.tradable and not previous.snapshot:
                windows[bisect_right(boundaries, now)].observe(previous, batch, depth)
            if next_sample is not None:
                while next_sample < now:
                    if previous.tradable and not previous.snapshot:
                        points.append(
                            BookPoint(
                                next_sample,
                                previous.event_ns,
                                previous.sequence,
                                previous.instrument,
                                previous.bids,
                                previous.asks,
                                previous.orders,
                            )
                        )
                    next_sample += sample_ns
        if point.snapshot:
            active.clear()
            heap.clear()
        else:
            for e in batch:
                if not e.flags & (SNAPSHOT | BAD_RECV) and e.recv_ns >= e.event_ns:
                    delay_count += 1
                    if len(capture_delay) < 10000:
                        capture_delay.append(e.recv_ns - e.event_ns)
                    else:
                        index = int(delay_rng.integers(delay_count))
                        if index < len(capture_delay):
                            capture_delay[index] = e.recv_ns - e.event_ns
                if e.action == "F" and e.order_id in active:
                    item = active[e.order_id]
                    if now <= item["end"]:
                        if not item["filled"] and now <= item["fill_until"]:
                            item["filled"] = True
                            item["fill_price"] = e.price
                            item["end"] = now + horizon_ns
                            heapq.heappush(heap, (item["end"], e.order_id))
            if point.tradable:
                for e in batch:
                    if e.action != "A" or e.order_id not in book.orders:
                        continue
                    adds += 1
                    if adds % probe_stride or e.order_id in active:
                        continue
                    order = book.orders[e.order_id]
                    active[e.order_id] = dict(
                        start=now,
                        end=now + horizon_ns,
                        order_id=e.order_id,
                        features=vector(
                            point, order.side, order.price, book.ahead(e.order_id), variance
                        ),
                        filled=False,
                        fill_price=None,
                        fill_until=now + horizon_ns,
                        size=order.size,
                    )
                    heapq.heappush(heap, (now + horizon_ns, e.order_id))
        if next_sample is None:
            next_sample = ((now // sample_ns) + 1) * sample_ns
        previous = point
    # Right-censored probes are retained as a count, never fabricated negative labels.
    audit.counts["censored_probes"] += len(active)
    audit.counts["matured_probes"] += len(probes)
    return MarketDataset(points, probes, windows, audit, capture_delay, sample_ns, boundaries)


def fit_observed_orders(
    dataset: MarketDataset, train_end: int, validation_end: int
) -> dict[str, Any]:
    """Predict observed live-order outcomes, not the fills of hypothetical own quotes."""
    train = [r for r in dataset.probes if r["end"] < train_end]
    validation = [
        r for r in dataset.probes if train_end <= r["start"] and r["end"] < validation_end
    ]
    test = [r for r in dataset.probes if r["start"] >= validation_end]
    if min(len(train), len(validation), len(test)) < 3:
        raise ValueError("Each chronological fold needs at least three matured observed orders.")
    x = np.asarray([r["features"] for r in train])
    y = np.asarray([r["target"] for r in train])
    model = fit_model(
        x,
        y,
        np.asarray([r["start"] for r in train]),
        np.asarray([r["end"] for r in train]),
        train_end,
        logistic=True,
    )
    prior = float(y.mean())

    def evaluate(rows: list[dict[str, Any]]) -> dict[str, Any]:
        actual = np.asarray([r["target"] for r in rows])
        predicted = model.predict([r["features"] for r in rows])
        bins = []
        for low in [0, 0.2, 0.4, 0.6, 0.8]:
            mask = (predicted >= low) & (predicted < (low + 0.2) if low < 0.8 else predicted <= 1)
            if mask.any():
                bins.append(
                    dict(
                        count=int(mask.sum()),
                        predicted=float(predicted[mask].mean()),
                        observed=float(actual[mask].mean()),
                    )
                )
        return dict(
            count=len(rows),
            brier=float(np.mean((predicted - actual) ** 2)),
            constant_prior_brier=float(np.mean((prior - actual) ** 2)),
            observed_fill_rate=float(actual.mean()),
            reliability=bins,
        )

    return dict(
        model=model.record(),
        training_count=len(train),
        validation=evaluate(validation),
        test=evaluate(test),
        training_prior=prior,
        target="Any subsequent reported fill of an observed order before its label horizon.",
        boundary="Post-event observational landmarks; not an own-order causal fill model.",
    )


def fit_event_rates(dataset: MarketDataset, train_end: int) -> dict[str, Any]:
    if not dataset.boundaries or dataset.boundaries[0] != train_end:
        raise ValueError("Training end must equal the first declared exposure boundary.")
    window = dataset.windows[0]
    exposure = sum(window.exposure_seconds.values())
    if exposure <= 0 or not window.counts:
        raise ValueError("No valid training exposure/events.")
    totals: Counter[str] = Counter()
    for counts in window.counts.values():
        totals.update(counts)
    global_rates = {k: totals[k] / exposure for k in ["A", "C", "M", "T"]}
    # One second of pooled prior exposure prevents unidentified zero-dwell bins.
    rates = {
        str(b): {
            k: (counts[k] + global_rates[k]) / (window.exposure_seconds.get(b, 0) + 1)
            for k in global_rates
        }
        for b, counts in window.counts.items()
    }
    training_points = [p for p in dataset.points if p.recv_ns < train_end and p.tradable]
    if not training_points:
        raise ValueError("No sampled training book.")
    spreads = [p.asks[0][0] - p.bids[0][0] for p in training_points]
    levels = {
        side: [
            float(
                np.mean(
                    [
                        getattr(p, side)[i][1] if len(getattr(p, side)) > i else 0
                        for p in training_points
                    ]
                )
            )
            for i in range(10)
        ]
        for side in ["bids", "asks"]
    }
    return dict(
        rates=rates,
        global_rates=global_rates,
        prior_exposure_seconds=1.0,
        sizes={k: dict(v) for k, v in window.sizes.items()},
        sides={k: dict(v) for k, v in window.sides.items()},
        offsets={k: dict(v) for k, v in window.offsets.items()},
        initial_spread=max(1, int(np.median(spreads))),
        initial_depth=levels,
        exposure_seconds=exposure,
        train_end=train_end,
        depth_bins=DEPTH_BINS,
        assumption="Top-ten event-rate model; uniform cancellation identities within visible side.",
    )


def _draw(histogram: dict[Any, Any], rng: np.random.Generator) -> Any:
    keys = list(histogram)
    weights = np.asarray(list(histogram.values()), float)
    return keys[int(rng.choice(len(keys), p=weights / weights.sum()))]


def generated_events(
    profile: dict[str, Any], seed: int, duration_ns: int, *, max_events: int = 100000
) -> Iterator[FeedEvent]:
    """A fitted point-process baseline, not a neural generator or an equilibrium."""
    if duration_ns <= 0 or max_events < 1:
        raise ValueError("Use positive generation duration/event budget.")
    rng = np.random.default_rng(seed)
    book = OrderBook()
    ordinal = 0
    oid = 0
    now = 0
    seq = 0

    def event(
        action: str, side: str, price: int | None, size: int, order: int, flags: int = LAST
    ) -> FeedEvent:
        nonlocal ordinal
        ordinal += 1
        return FeedEvent(
            ordinal, now, now, "generated", action, side, price, size, order, seq, flags=flags
        )

    reset = event("R", "N", None, 0, 0, SNAPSHOT)
    book.apply(reset)
    yield reset
    for side, name in [("B", "bids"), ("A", "asks")]:
        for distance, total in enumerate(profile["initial_depth"][name]):
            remaining = max(1, round(total))
            price = (
                10000 - distance if side == "B" else 10000 + profile["initial_spread"] + distance
            )
            while remaining:
                size = min(remaining, int(_draw(profile["sizes"].get("A", {1: 1}), rng)))
                oid += 1
                row = event("A", side, price, size, oid, SNAPSHOT)
                book.apply(row)
                yield row
                remaining -= size
    yield event("N", "N", None, 0, 0, SNAPSHOT | LAST)
    for _ in range(max_events):
        point = book.point(event("N", "N", None, 0, 0))
        rates = profile["rates"].get(str(depth_bin(point)), profile["global_rates"])
        total = sum(rates.values())
        if total <= 0:
            break
        waiting = max(1, round(float(rng.exponential(1 / total)) * 1e9))
        if now + waiting > duration_ns:
            now = duration_ns
            break
        now += waiting
        seq += 1
        kind = str(_draw(rates, rng))
        side = str(_draw(profile["sides"][kind], rng))
        size = int(_draw(profile["sizes"][kind], rng))
        rows = []
        if kind in {"C", "M"}:
            visible = set(p for p, _ in (point.bids if side == "B" else point.asks))
            candidates = [
                i for i, o in book.orders.items() if o.side == side and o.price in visible
            ]
            if candidates:
                chosen = int(rng.choice(candidates))
                old = book.orders[chosen]
                rows = [
                    event(
                        kind, side, old.price, min(size, old.size) if kind == "C" else size, chosen
                    )
                ]
        elif kind == "A":
            levels = point.bids if side == "B" else point.asks
            touch = (
                levels[0][0]
                if levels
                else (10000 if side == "B" else 10000 + profile["initial_spread"])
            )
            offset = int(_draw(profile["offsets"].get("A", {0: 1}), rng))
            price = touch + (-offset if side == "B" else offset)
            opposite = point.asks if side == "B" else point.bids
            if opposite:
                price = (
                    min(price, opposite[0][0] - 1)
                    if side == "B"
                    else max(price, opposite[0][0] + 1)
                )
            oid += 1
            rows = [event("A", side, price, size, oid)]
        elif kind == "T":
            passive = "A" if side == "B" else "B"
            price_levels = sorted(book.levels[passive], reverse=passive == "B")
            for price in price_levels:
                if size == 0:
                    break
                fills = []
                for order, quantity in list(book.levels[passive][price].items()):
                    quantity = min(quantity, size)
                    fills.append((order, quantity))
                    size -= quantity
                    if size == 0:
                        break
                rows.append(event("T", side, price, sum(q for _, q in fills), 0, 0))
                for order, quantity in fills:
                    rows.extend(
                        [
                            event("F", passive, price, quantity, order, 0),
                            event("C", passive, price, quantity, order, 0),
                        ]
                    )
        if not rows:
            rows = [event("N", "N", None, 0, 0)]
        for i, row in enumerate(rows):
            row = FeedEvent(**{**asdict(row), "flags": LAST if i == len(rows) - 1 else 0})
            book.apply(row)
            yield row
    # An explicit terminal observation prevents silently fabricating a full horizon.
    seq += 1
    yield event("N", "N", None, 0, 0)


def fidelity(reference: list[BookPoint], candidate: list[BookPoint]) -> dict[str, Any]:
    def samples(points: list[BookPoint]) -> dict[str, list[float]]:
        valid = [p for p in points if p.tradable]
        if not valid:
            raise ValueError("Fidelity needs nonempty tradable clock samples.")
        mid = [float(p.mid) for p in valid if p.mid is not None]
        spacing = min(
            (b.recv_ns - a.recv_ns for a, b in zip(valid, valid[1:], strict=False)), default=0
        )
        changes = [
            b - a
            for i, (a, b) in enumerate(zip(mid, mid[1:], strict=False))
            if valid[i + 1].recv_ns - valid[i].recv_ns == spacing
        ]
        return dict(
            spread=[float(p.asks[0][0] - p.bids[0][0]) for p in valid],
            depth=[float(sum(q for _, q in p.bids + p.asks)) for p in valid],
            imbalance=[p.imbalance for p in valid],
            returns=changes,
            absolute_returns=np.abs(changes).tolist(),
        )

    reference = [p for p in reference if p.tradable]
    candidate = [p for p in candidate if p.tradable]
    a, b = samples(reference), samples(candidate)
    result: dict[str, Any] = {}
    for name in a:
        if a[name] and b[name]:
            result[name] = dict(
                reference=sequence_statistics(a[name]),
                candidate=sequence_statistics(b[name]),
                distance=compare_distributions(a[name], b[name]),
            )
    for label, sign in [("bid_heavy", 1), ("ask_heavy", -1)]:
        x = [v for p, v in zip(reference, a["spread"], strict=True) if sign * p.imbalance > 0.3]
        y = [v for p, v in zip(candidate, b["spread"], strict=True) if sign * p.imbalance > 0.3]
        result[label] = {
            "reference_count": len(x),
            "candidate_count": len(y),
            "distance": compare_distributions(x, y) if x and y else None,
        }
    return result


def fit_returns(
    points: list[BookPoint], train_end: int, validation_end: int, horizon_ns: int
) -> dict[str, Any]:
    """Unconditional next-mark forecast with fully matured chronological labels."""
    usable = [p for p in points if p.tradable]
    times = [p.recv_ns for p in usable]
    rows: list[dict[str, Any]] = []
    variance = 0.0
    previous = None
    for p in usable:
        if previous is not None and previous.mid is not None and p.mid is not None:
            dt = (p.recv_ns - previous.recv_ns) / 1e9
            if dt > 0:
                weight = -math.expm1(-dt / 0.05)
                variance = (1 - weight) * variance + weight * (p.mid - previous.mid) ** 2 / dt
        target_time = p.recv_ns + horizon_ns
        index = bisect_right(times, target_time) - 1
        if p.mid is not None and target_time <= times[-1] and index >= 0:
            future = usable[index]
            if future.recv_ns != target_time:
                previous = p
                continue
            assert future.mid is not None
            rows.append(
                dict(
                    start=p.recv_ns,
                    end=target_time,
                    features=vector(p, "B", p.bids[0][0], p.bids[0][1], variance),
                    target=float(future.mid) - p.mid,
                )
            )
        previous = p
    folds = [
        [r for r in rows if r["end"] < train_end],
        [r for r in rows if train_end <= r["start"] and r["end"] < validation_end],
        [r for r in rows if r["start"] >= validation_end],
    ]
    if min(map(len, folds)) < 3:
        raise ValueError("Return forecast needs three matured points in every chronological fold.")
    train = folds[0]
    model = fit_model(
        [r["features"] for r in train],
        [r["target"] for r in train],
        [r["start"] for r in train],
        [r["end"] for r in train],
        train_end,
    )

    def evaluate(rows: list[dict[str, Any]]) -> dict[str, Any]:
        actual = np.asarray([r["target"] for r in rows])
        prediction = model.predict([r["features"] for r in rows])
        return dict(
            count=len(rows),
            mae_ticks=float(np.mean(abs(actual - prediction))),
            zero_forecast_mae_ticks=float(np.mean(abs(actual))),
            directional_hit_rate=float(np.mean(np.sign(actual) == np.sign(prediction))),
        )

    return dict(
        model=model.record(),
        training_count=len(train),
        horizon_ns=horizon_ns,
        validation=evaluate(folds[1]),
        test=evaluate(folds[2]),
        boundary="Clock-sampled next-midpoint prediction; no order execution implied.",
    )


def fit_conditional_markouts(
    dataset: MarketDataset, train_end: int, validation_end: int
) -> dict[str, Any]:
    rows = [r for r in dataset.probes if r["markout_ticks"] is not None]
    train = [r for r in rows if r["end"] < train_end]
    test = [r for r in rows if r["start"] >= validation_end]
    if min(len(train), len(test)) < 3:
        raise ValueError("Insufficient matured filled-order markouts.")
    model = fit_model(
        [r["features"] for r in train],
        [r["markout_ticks"] for r in train],
        [r["start"] for r in train],
        [r["end"] for r in train],
        train_end,
    )
    prediction = model.predict([r["features"] for r in test])
    target = np.asarray([r["markout_ticks"] for r in test])
    prior = float(np.mean([r["markout_ticks"] for r in train]))
    return dict(
        model=model.record(),
        test_count=len(test),
        mae_ticks=float(np.mean(abs(target - prediction))),
        constant_mean_mae_ticks=float(np.mean(abs(target - prior))),
        target="Signed midpoint minus actual first fill price, one label horizon after that fill.",
        boundary="Conditional on observed participant execution and cancellation policy.",
    )
