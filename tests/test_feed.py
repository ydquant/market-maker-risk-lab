"""Independent order-state oracles and exact provider-normalization examples."""

import csv
import gzip
from dataclasses import replace
from random import Random

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from mmrl.feed import (
    BAD_BOOK,
    BAD_RECV,
    LAST,
    MBP,
    SNAPSHOT,
    TOB,
    BookPoint,
    FeedAudit,
    FeedEvent,
    FeedSpec,
    OrderBook,
    compare_bbo,
    file_digest,
    price_ticks,
    read_bbo,
    read_mbo,
    reconstruct,
    timestamp_ns,
)


def event(action="N", side="N", price=None, size=0, oid=0, time=0, seq=0, flags=LAST):
    return FeedEvent(seq, time, time, "1", action, side, price, size, oid, seq, flags=flags)


def initial():
    return [
        event("R", flags=SNAPSHOT),
        event("A", "B", 100, 2, 1, flags=SNAPSHOT),
        event("A", "A", 102, 3, 2, flags=SNAPSHOT | LAST),
    ]


def test_exact_time_and_price_units():
    assert timestamp_ns("2025-09-22T00:00:00.123456789Z") == 1758499200123456789
    assert timestamp_ns("1970-01-01T00:00:01Z") == timestamp_ns("1000000000") == 10**9
    assert price_ticks("-0.50", "0.25") == -2
    assert price_ticks("1250000000", ".25", "fixed") == 5
    assert price_ticks("9223372036854775807", ".25", "fixed") is None
    assert price_ticks("", ".25") is None
    for value in [True, -1, "1969-12-31T23:59:59Z", "2025-01-01", "1.1"]:
        with pytest.raises(ValueError):
            timestamp_ns(value)
    for value, tick, encoding in [
        (".1", ".25", "decimal"),
        ("NaN", "1", "decimal"),
        ("x", "1", "decimal"),
        ("", "0", "fixed"),
        ("1", "1", "x"),
    ]:
        with pytest.raises(ValueError):
            price_ticks(value, tick, encoding)


@pytest.mark.parametrize(
    "change",
    [
        dict(action="X"),
        dict(side="X"),
        dict(size=-1),
        dict(recv_ns=True),
        dict(price=1.5),
        dict(instrument=""),
        dict(action="A"),
        dict(action="T"),
    ],
)
def test_invalid_normalized_records(change):
    with pytest.raises(ValueError):
        replace(event(), **change)


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(symbol=""),
        dict(tick_size="0"),
        dict(tick_value_cents=True),
        dict(price_encoding="float"),
        dict(evidence_kind="realish"),
        dict(instrument_id=""),
    ],
)
def test_invalid_feed_spec(kwargs):
    with pytest.raises(ValueError):
        FeedSpec(**(dict(symbol="TEST", tick_size="1", tick_value_cents=100) | kwargs))


def test_fifo_modifications_and_trade_information():
    book = OrderBook()
    for e in initial() + [event("A", "B", 100, 1, 3, seq=1)]:
        book.apply(e)
    assert book.ahead(3) == 2
    book.apply(event("T", "A", 100, 1, time=1))
    book.apply(event("F", "B", 100, 1, 1, time=1))
    assert book.orders[1].size == 2  # F is not another book deletion.
    book.apply(event("M", "B", 100, 1, 1, seq=2))
    assert book.ahead(3) == 1
    book.apply(event("M", "B", 100, 3, 1, seq=3))
    assert book.ahead(1) == 1 and book.ahead(3) == 0
    book.apply(event("M", "B", 99, 2, 1, seq=4))
    assert list(book.levels["B"][99]) == [1]
    book.apply(event("C", "B", 100, 1, 3))
    book.apply(event("M", "B", 99, 0, 1))
    assert book.point(event()).mid is None
    book.apply(event("R"))
    assert not book.orders and not book.totals["A"]


@pytest.mark.parametrize(
    "row",
    [
        event("A", "B", 100, 1, 1),
        event("C", "A", 102, 4, 2),
        event("C", "A", 101, 1, 2),
        event("C", "B", 100, 1, 99),
        event("M", "B", 100, 1, 2),
        event(flags=TOB),
        event(flags=MBP),
    ],
)
def test_inconsistent_changes_fail(row):
    book = OrderBook()
    for e in initial():
        book.apply(e)
    with pytest.raises(ValueError):
        book.apply(row)
    with pytest.raises(ValueError):
        OrderBook().apply(event("A", "B", 1, 1, 1))


@given(st.integers(0, 2**32 - 1))
@settings(max_examples=30, deadline=None)
def test_book_matches_independent_dictionary(seed):
    rng = Random(seed)
    expected = {}
    book = OrderBook()
    book.apply(event("R"))
    for step in range(1, 100):
        if expected and rng.random() < 0.6:
            oid = rng.choice(list(expected))
            side, price, quantity = expected[oid]
            if rng.random() < 0.5:
                removed = rng.randint(1, quantity)
                row = event("C", side, price, removed, oid, seq=step)
                if removed == quantity:
                    del expected[oid]
                else:
                    expected[oid] = (side, price, quantity - removed)
            else:
                quantity = rng.randint(0, 5)
                price += rng.randint(-1, 1)
                row = event("M", side, price, quantity, oid, seq=step)
                if quantity:
                    expected[oid] = (side, price, quantity)
                else:
                    del expected[oid]
        else:
            side = rng.choice(["B", "A"])
            price, quantity = rng.randint(95, 105), rng.randint(1, 5)
            expected[step] = (side, price, quantity)
            row = event("A", side, price, quantity, step, seq=step)
        book.apply(row)
        for side in ["A", "B"]:
            totals = {}
            for s, p, q in expected.values():
                if s == side:
                    totals[p] = totals.get(p, 0) + q
            assert book.totals[side] == totals
        assert sum(o.size for o in book.orders.values()) == sum(q for _, _, q in expected.values())


def test_atomicity_gaps_resync_and_late_records():
    audit = FeedAudit()
    rows = (
        initial()
        + [event("C", "B", 100, 1, 999, time=1, seq=1), event("N", time=2, seq=2)]
        + [replace(e, recv_ns=3) for e in initial()]
    )
    points = [p for p, _, _ in reconstruct(iter(rows), strict=False, audit=audit)]
    assert len(points) == 2 and audit.counts["invalid_records"] == 1
    assert audit.errors[0]["ordinal"] == 1
    with pytest.raises(ValueError):
        list(reconstruct(iter(rows)))
    with pytest.raises(ValueError):
        list(reconstruct(iter(initial()[:-1])))
    audit = FeedAudit()
    assert list(reconstruct(iter(initial()[:-1]), strict=False, audit=audit)) == []
    assert audit.counts["incomplete_final_events"] == 1
    with pytest.raises(ValueError):
        list(reconstruct(iter([]), depth=0))
    for row in [
        event(time=1, seq=2, flags=BAD_BOOK | LAST),
        replace(event(time=1), event_ns=2, flags=BAD_RECV | LAST),
    ]:
        audit = FeedAudit()
        if row.flags & BAD_BOOK:
            with pytest.raises(ValueError):
                audit.check(row, False)
        else:
            audit.check(row, False)
            assert audit.counts["unusable_capture_latency"] == 1
    audit = FeedAudit()
    audit.check(event(time=10, seq=5), False)
    with pytest.raises(ValueError):
        audit.check(event(time=9, seq=5), False)
    with pytest.raises(ValueError):
        audit.check(event(time=11, seq=4), False)
    audit.check(event(time=12, seq=10), False)
    assert audit.counts["sequence_jumps"] == 1
    with pytest.raises(ValueError):
        audit.check(event(time=13, seq=12), True)


def test_crossed_and_locked_books_are_not_silently_removed():
    rows = initial() + [event("M", "B", 102, 2, 1, time=1)]
    points = [p for p, _, _ in reconstruct(iter(rows))]
    assert not points[-1].tradable and points[-1].mid == 102
    assert points[0].imbalance == -0.2
    assert BookPoint(0, 0, 0, "1", (), (), 0).imbalance == 0


def test_bbo_join_reports_coverage_and_differences():
    points = [p for p, _, _ in reconstruct(iter(initial()))]
    good = dict(event_ns=0, sequence=0, instrument="1", bid=(100, 2), ask=(102, 3))
    assert compare_bbo(iter(points), iter([good]))["counts"] == {
        "compared": 1,
        "unmatched_reference": 0,
    }
    bad = good | {"bid": (99, 2)}
    assert compare_bbo(iter(points), iter([bad]))["counts"]["mismatched"] == 1
    report = compare_bbo(iter([replace(points[0], event_ns=2)]), iter([good]))
    assert (
        report["counts"]["unmatched_reconstruction"] == report["counts"]["unmatched_reference"] == 1
    )
    assert compare_bbo(iter([]), iter([good]))["counts"]["unmatched_reference"] == 1


def test_csv_gzip_filter_exact_prices_and_ambiguous_symbols(tmp_path):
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
    rows = [
        dict(zip(fields, ["1", "1", "1", "A", "B", "1.25", "1", "1", "128", "1", "X"], strict=True))
    ]
    path = tmp_path / "mbo.csv"
    with path.open("w") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    gz = tmp_path / "mbo.csv.gz"
    gz.write_bytes(gzip.compress(path.read_bytes()))
    spec = FeedSpec("X", ".25", 1)
    assert list(read_mbo(gz, spec))[0].price == 5
    assert file_digest(gz) != file_digest(path)
    assert not list(read_mbo(path, replace(spec, symbol="Y")))
    assert not list(read_mbo(path, replace(spec, instrument_id="2")))
    path.write_text("x\n1\n")
    with pytest.raises(ValueError):
        list(read_mbo(path, spec))
    fields.remove("symbol")
    with path.open("w") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerow({k: v for k, v in rows[0].items() if k != "symbol"})
    with pytest.raises(ValueError):
        list(read_mbo(path, spec))
    assert len(list(read_mbo(path, replace(spec, instrument_id="1")))) == 1
    bbo = tmp_path / "bbo.csv"
    bbo.write_text(
        "ts_event,instrument_id,action,flags,sequence,symbol,bid_px_00,bid_sz_00,ask_px_00,ask_sz_00\n1,1,T,128,1,X,1,1,2,2\n2,1,A,0,2,X,1,1,2,2\n3,1,A,128,3,X,1,1,2,2\n"
    )
    assert len(list(read_bbo(bbo, spec))) == 1


def test_plain_book_clear_marks_a_segment_boundary_and_join_rejects_unsorted_keys():
    points = [p for p, _, _ in reconstruct(iter(initial() + [event("R", time=1, seq=1)]))]
    assert points[-1].snapshot and points[-1].mid is None
    refs = [dict(event_ns=0, sequence=0, instrument="1", bid=(100, 2), ask=(102, 3))]
    with pytest.raises(ValueError, match="reconstruction keys"):
        compare_bbo(iter(points[::-1]), iter(refs))
    with pytest.raises(ValueError, match="reference keys"):
        compare_bbo(iter([]), iter([refs[0] | dict(event_ns=2), refs[0]]))
