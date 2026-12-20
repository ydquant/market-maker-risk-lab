"""Write a small hand-designed feed for examples and CI, never empirical evidence."""

import argparse
import csv
import json
from dataclasses import asdict
from pathlib import Path

from mmrl.feed import LAST, SNAPSHOT, FeedEvent, FeedSpec, reconstruct


def fixture_events(steps=600):
    sequence = 0
    ordinal = 0

    def row(now, action, side, price, size, oid, flags=0):
        nonlocal ordinal
        ordinal += 1
        return FeedEvent(
            ordinal, now, now, "1", action, side, price, size, oid, sequence, flags=flags
        )

    yield row(0, "R", "N", None, 0, 0, SNAPSHOT)
    yield row(0, "A", "B", 99, 1, 1, SNAPSHOT)
    yield row(0, "A", "A", 103, 1, 2, SNAPSHOT | LAST)
    previous = []
    for i in range(1, steps + 1):
        sequence += 1
        now = i * 100_000_000
        for oid, side, price in previous:
            yield row(now, "C", side, price, 1, oid)
        bid, ask = 2 * i + 1, 2 * i + 2
        yield row(now, "A", "B", 100, 1, bid)
        yield row(now, "A", "A", 102, 1, ask, LAST)
        filled = (bid, "B", 100) if i % 2 == 0 else (ask, "A", 102)
        previous = [(ask, "A", 102)] if i % 2 == 0 else [(bid, "B", 100)]
        sequence += 1
        oid, side, price = filled
        yield row(now + 50_000_000, "T", "A" if side == "B" else "B", price, 1, 0)
        yield row(now + 50_000_000, "F", side, price, 1, oid)
        yield row(now + 50_000_000, "C", side, price, 1, oid, LAST)


def write_fixture(directory, steps=600):
    directory.mkdir(parents=True, exist_ok=True)
    spec = FeedSpec("FIXTURE", "1", 100, evidence_kind="synthetic_fixture", instrument_id="1")
    (directory / "feed.json").write_text(json.dumps(asdict(spec), indent=2) + "\n")
    fields = [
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
        "symbol",
    ]
    with (directory / "mbo.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for e in fixture_events(steps):
            writer.writerow(
                dict(
                    ts_recv=e.recv_ns,
                    ts_event=e.event_ns,
                    instrument_id=e.instrument,
                    action=e.action,
                    side=e.side,
                    price=e.price if e.price is not None else "",
                    size=e.size,
                    order_id=e.order_id,
                    flags=e.flags,
                    sequence=e.sequence,
                    symbol=spec.symbol,
                )
            )
    fields = [
        "ts_event",
        "instrument_id",
        "action",
        "flags",
        "sequence",
        "symbol",
        "bid_px_00",
        "bid_sz_00",
        "ask_px_00",
        "ask_sz_00",
    ]
    with (directory / "reference.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for p, _, _ in reconstruct(fixture_events(steps)):
            writer.writerow(
                dict(
                    ts_event=p.event_ns,
                    instrument_id=p.instrument,
                    action="A",
                    flags=LAST,
                    sequence=p.sequence,
                    symbol=spec.symbol,
                    bid_px_00=p.bids[0][0],
                    bid_sz_00=p.bids[0][1],
                    ask_px_00=p.asks[0][0],
                    ask_sz_00=p.asks[0][1],
                )
            )
    return spec


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--steps", type=int, default=600)
    args = parser.parse_args()
    write_fixture(args.output, args.steps)
