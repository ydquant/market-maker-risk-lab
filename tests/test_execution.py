"""Order/cancel races, delayed local risk and an independent futures P&L oracle."""

import json
from dataclasses import replace

import pytest

from mmrl.cli import main
from mmrl.execution import PassiveReplay, ReplaySettings, validate_own_reports
from mmrl.feed import FeedEvent, OrderBook


def row(time, action="N", side="N", price=None, size=0, oid=0):
    return FeedEvent(time, time, time, "1", action, side, price, size, oid, time)


def setup(mode="trade_through", **kwargs):
    book = OrderBook()
    for r in [
        row(0, "R"),
        row(0, "A", "B", 100, 2, 1),
        row(0, "A", "B", 99, 1, 9),
        row(0, "A", "A", 104, 1, 10),
        row(0, "A", "A", 102, 2, 2),
    ]:
        book.apply(r)
    settings = ReplaySettings("X", 100, 0, 100, decision_ns=10, gateway_ns=1, report_ns=1, **kwargs)
    replay = PassiveReplay(settings, mode)
    for now in [0, 1]:
        r = row(now)
        replay.update(book.point(r), (r,), book)
    assert all(q.actual_status == "live" for q in replay.quotes.values())
    return replay, book


def advance(replay, book, now, rows=None):
    rows = rows or [row(now)]
    for r in rows:
        book.apply(r)
    replay.update(book.point(rows[-1]), tuple(rows), book)


def test_cancel_race_keeps_liability_and_delivers_position_later():
    replay, book = setup(inventory_limit=1)
    bid = next(q for q in replay.quotes.values() if q.side == "B")
    replay.cancel(bid, 1)
    assert replay.bounds() == (-1, 1)
    advance(replay, book, 2, [row(2, "T", "A", 99, 1)])
    assert replay.account.positions["X"] == 1 and replay.local_position == 0
    assert replay.bounds() == (-1, 1) and bid.actual_status == "filled"
    advance(replay, book, 4)
    assert replay.local_position == 1 and replay.bounds() == (0, 1)
    result = replay.finish()
    # Buy at 100, mark at 101, $1 tick, $1 fee => zero P&L.
    assert result["marked_pnl_cents"] == 0
    assert result["execution_edge_cents"] == result["fees_cents"] == 100
    assert result["holding_pnl_cents"] == 0
    assert result["live_order_liability"] == result["residual_inventory"] == 1
    assert result["inventory_unit_seconds"] == pytest.approx(2e-9)


def test_visible_queue_needs_volume_behind_us_not_just_a_depleted_front():
    replay, book = setup("visible_queue")
    advance(
        replay,
        book,
        2,
        [row(2, "T", "A", 100, 2), row(2, "F", "B", 100, 2, 1), row(2, "C", "B", 100, 2, 1)],
    )
    assert not replay.fills
    advance(replay, book, 3, [row(3, "A", "B", 100, 1, 3)])
    advance(
        replay,
        book,
        4,
        [row(4, "T", "A", 100, 1), row(4, "F", "B", 100, 1, 3), row(4, "C", "B", 100, 1, 3)],
    )
    assert len(replay.fills) == 1
    assert replay.finish()["marked_pnl_cents"] < 0  # Residual mid has moved, retained honestly.


def test_modify_reduction_then_increase_loses_priority():
    replay, book = setup("visible_queue")
    advance(replay, book, 2, [row(2, "M", "B", 100, 1, 1)])
    bid = next(q for q in replay.quotes.values() if q.side == "B")
    assert bid.ahead == {1: 1}
    advance(replay, book, 3, [row(3, "M", "B", 100, 2, 1)])
    assert not bid.ahead
    advance(
        replay,
        book,
        4,
        [row(4, "T", "A", 100, 1), row(4, "F", "B", 100, 1, 1), row(4, "C", "B", 100, 1, 1)],
    )
    assert len(replay.fills) == 1


def test_risk_capital_stop_and_reject_handling():
    replay, book = setup(capital_cents=1)
    assert not replay.quotes and replay.counters["risk_rejections"] == 2
    replay, book = setup(quote_stop_ns=2)
    advance(replay, book, 2)
    assert all(q.cancel_pending for q in replay.quotes.values())
    advance(replay, book, 3)
    advance(replay, book, 5)
    assert not replay.quotes and replay.finish()["live_order_liability"] == 0
    replay, book = setup()
    # Exchange post-only reject after a book move before the new order arrives.
    q = next(q for q in replay.quotes.values() if q.side == "B")
    q.actual_status = "new"
    q.price = 103
    replay.schedule(2, "new", q.order_id)
    replay.cancel(q, 0)  # Already due cancel sees a new order and is rejected.
    advance(replay, book, 2)
    advance(replay, book, 5)
    assert q.order_id not in replay.quotes
    assert replay.local_position == 0


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(tick_value_cents=0),
        dict(decision_ns=True),
        dict(end_ns=0),
        dict(gateway_ns=-1),
        dict(maker_fee_cents=-1),
        dict(quote_stop_ns=100),
    ],
)
def test_invalid_replay_settings(kwargs):
    defaults = dict(symbol="X", tick_value_cents=1, start_ns=0, end_ns=100)
    with pytest.raises(ValueError):
        ReplaySettings(**(defaults | kwargs))


def test_replay_rejects_bad_signals_resets_and_empty_windows():
    settings = ReplaySettings("X", 1, 0, 100)
    with pytest.raises(ValueError):
        PassiveReplay(settings, "optimistic")
    with pytest.raises(ValueError):
        PassiveReplay(settings, signal_scale=2)
    with pytest.raises(ValueError):
        PassiveReplay(settings, signals=[(1, 1.0, 1.0), (1, 1.0, 1.0)])
    with pytest.raises(ValueError):
        PassiveReplay(settings).finish()
    replay, book = setup()
    with pytest.raises(ValueError):
        replay.update(replace(book.point(row(2)), snapshot=True), (), book)
    before = replay.counters.copy()
    advance(replay, book, 100)
    assert replay.counters == before


def own_rows():
    return [
        dict(kind="send", recv_ns=0, order_id="a", symbol="X", side=1, quantity=2),
        dict(kind="ack", recv_ns=10, order_id="a"),
        dict(kind="cancel_request", recv_ns=20, order_id="a"),
        dict(kind="fill", recv_ns=25, order_id="a", execution_id="f1", quantity=1, price=100),
        dict(kind="fill", recv_ns=26, order_id="a", execution_id="f1", quantity=1, price=100),
        dict(kind="cancel_ack", recv_ns=30, order_id="a"),
    ]


def test_own_reports_deduplicate_economic_identity_and_measure_cancel_roundtrip(tmp_path):
    result = validate_own_reports(own_rows())
    assert result["unique_fills"] == 1 and result["positions"] == {"X": 1}
    assert result["acknowledgement_roundtrip_ns"] == [10]
    assert result["cancel_roundtrip_ns"] == [10]
    assert result["outstanding_units"] == 0
    assert validate_own_reports(own_rows()[:3])["outstanding_units"] == 2
    rows = own_rows()[:3] + [dict(kind="cancel_reject", recv_ns=25, order_id="a")]
    assert validate_own_reports(rows)["outstanding_units"] == 2
    rows.append(dict(kind="reject", recv_ns=26, order_id="a"))
    assert validate_own_reports(rows)["outstanding_units"] == 0
    path = tmp_path / "reports.json"
    path.write_text(json.dumps(own_rows()))
    output = tmp_path / "validation.json"
    main(["validate-execution", "--reports", str(path), "--output", str(output)])
    assert json.loads(output.read_text())["unique_fills"] == 1


@pytest.mark.parametrize(
    "replacement",
    [
        dict(recv_ns=-1),
        dict(recv_ns=1.1),
        dict(side=True),
        dict(quantity=1.2),
        dict(quantity=0),
        dict(symbol=""),
        dict(order_id=""),
    ],
)
def test_invalid_own_send(replacement):
    with pytest.raises(ValueError):
        validate_own_reports([own_rows()[0] | replacement])


def test_invalid_own_report_lifecycle_and_overfills():
    with pytest.raises(ValueError):
        validate_own_reports([], inventory_limit=0)
    send = own_rows()[0]
    for rows in [
        [send, send],
        [send, dict(kind="ack", recv_ns=1, order_id="z")],
        [send, dict(kind="cancel_ack", recv_ns=1, order_id="a")],
        [send, dict(kind="cancel_reject", recv_ns=1, order_id="a")],
        [send, dict(kind="x", recv_ns=1, order_id="a")],
        [send, own_rows()[3] | dict(quantity=3)],
        [send, own_rows()[3] | dict(quantity=1.2)],
        [send, own_rows()[3] | dict(price=1.2)],
        [send, own_rows()[3] | dict(execution_id="")],
        [send, own_rows()[3], own_rows()[4] | dict(price=101)],
        [send, own_rows()[3], own_rows()[4] | dict(recv_ns=24)],
        [send, dict(kind="send", recv_ns=1, order_id="b", symbol="X", side=1, quantity=1)],
    ]:
        with pytest.raises(ValueError):
            validate_own_reports(rows)
    # Opposite-side pending orders cannot excuse another buy reservation.
    rows = [send, dict(kind="send", recv_ns=1, order_id="b", symbol="X", side=-1, quantity=2)]
    assert validate_own_reports(rows)["outstanding_units"] == 4
