from dataclasses import replace

import pytest
from hypothesis import given
from hypothesis import strategies as st

from mmrl.core import Fill, Instrument, Side, Snapshot, Status
from mmrl.exchange import Exchange


def test_fifo_partial_fills_share_volume(exchange):
    exchange.submit("first", "maker1", "A", Side.SELL, 100, 3, 0)
    exchange.submit("second", "maker2", "A", Side.SELL, 100, 4, 0)
    _, fills = exchange.submit("take", "taker", "A", Side.BUY, 100, 5, 1, ioc=True)
    makers = [f for f in fills if f.maker]
    assert [(f.owner, f.quantity) for f in makers] == [("maker1", 3), ("maker2", 2)]
    assert exchange.orders["first"].status == Status.FILLED
    assert exchange.orders["second"].remaining == 2
    assert sum(int(f.side) * f.quantity for f in fills) == 0


def test_price_priority_before_time(exchange):
    exchange.submit("expensive", "one", "A", Side.SELL, 102, 3, 0)
    exchange.submit("cheap", "two", "A", Side.SELL, 101, 3, 1)
    _, fills = exchange.submit("t", "three", "A", Side.BUY, 101, 2, 2)
    assert [f.order_id for f in fills if f.maker] == ["cheap"]


def test_post_only_rejects_without_trading(exchange):
    exchange.submit("ask", "one", "A", Side.SELL, 100, 2, 0)
    order, fills = exchange.submit("bid", "two", "A", Side.BUY, 100, 2, 0, post_only=True)
    assert order.status == Status.REJECTED and not fills
    assert exchange.orders["ask"].remaining == 2


def test_self_trade_cancels_incoming_remainder(exchange):
    exchange.submit("ask", "same", "A", Side.SELL, 100, 2, 0)
    order, fills = exchange.submit("bid", "same", "A", Side.BUY, 100, 3, 1)
    assert order.status == Status.CANCELLED and not fills
    assert exchange.orders["ask"].remaining == 2


def test_cancel_fill_race(exchange):
    exchange.submit("ask", "mm", "A", Side.SELL, 100, 2, 0)
    exchange.submit("take", "external", "A", Side.BUY, 100, 2, 1, ioc=True)
    assert not exchange.cancel("ask", 2)
    assert exchange.orders["ask"].status == Status.FILLED


def test_cancel_prevents_later_fill(exchange):
    exchange.submit("ask", "mm", "A", Side.SELL, 100, 2, 0)
    assert exchange.cancel("ask", 1)
    order, fills = exchange.submit("take", "external", "A", Side.BUY, 100, 2, 2, ioc=True)
    assert not fills and order.status == Status.EXPIRED


def test_reduction_preserves_priority(exchange):
    exchange.submit("one", "one", "A", Side.BUY, 100, 5, 0)
    exchange.submit("two", "two", "A", Side.BUY, 100, 3, 1)
    assert exchange.ahead("two") == 5
    exchange.reduce("one", 2, 2)
    assert exchange.ahead("two") == 2
    with pytest.raises(ValueError):
        exchange.reduce("one", 3, 3)
    assert exchange.snapshot("A").bids == ((100, 5),)


def test_snapshot_mid_and_empty_sides(exchange):
    assert exchange.snapshot("A").mid is None
    assert exchange.snapshot("A").imbalance == 0
    exchange.submit("b", "b", "A", Side.BUY, 99, 3, 0)
    exchange.submit("a", "a", "A", Side.SELL, 102, 1, 0)
    assert float(exchange.snapshot("A").mid) == 100.5
    assert exchange.snapshot("A").imbalance == 0.5


@pytest.mark.parametrize("value", [0, -1, 1.5, True])
def test_invalid_order_units(exchange, value):
    with pytest.raises(ValueError):
        exchange.submit("x", "mm", "A", Side.BUY, value, 1, 0)
    with pytest.raises(ValueError):
        exchange.submit("x", "mm", "A", Side.BUY, 100, value, 0)


def test_invalid_exchange_requests(exchange):
    for symbols in [[], [Instrument("A"), Instrument("A")]]:
        with pytest.raises(ValueError):
            Exchange(symbols)
    for name, tick in [("", 1), ("A", 0), ("A", True)]:
        with pytest.raises(ValueError):
            Instrument(name, tick)
    with pytest.raises(ValueError):
        exchange.live("missing")
    with pytest.raises(ValueError):
        exchange.submit("x", "mm", "A", 0, 100, 1, 0)
    with pytest.raises(ValueError):
        exchange.submit("x", "", "A", Side.BUY, 100, 1, 0)
    with pytest.raises(ValueError):
        exchange.submit("x", "mm", "A", Side.BUY, 100, 1, 0, post_only=True, ioc=True)
    exchange.submit("x", "mm", "A", Side.BUY, 100, 1, 2)
    with pytest.raises(ValueError):
        exchange.submit("x", "mm", "A", Side.BUY, 100, 1, 2)
    with pytest.raises(ValueError):
        exchange.cancel("x", 1)
    exchange.cancel("x", 2)
    with pytest.raises(ValueError):
        exchange.reduce("x", 1, 2)


@given(st.integers(1, 100), st.integers(1, 100), st.integers(1, 300))
def test_volume_and_side_conservation(a, b, aggressive):
    book = Exchange([Instrument("A")])
    book.submit("a", "a", "A", Side.BUY, 100, a, 0)
    book.submit("b", "b", "A", Side.BUY, 100, b, 0)
    order, fills = book.submit("c", "c", "A", Side.SELL, 99, aggressive, 1, ioc=True)
    assert sum(f.quantity for f in fills if f.maker) == min(a + b, aggressive)
    assert sum(int(f.side) * f.quantity for f in fills) == 0
    assert order.remaining == max(0, aggressive - a - b)


def test_fill_record_validation():
    valid = Fill("f", "o", "mm", "A", Side.BUY, 100, 1, 0, True)
    for kwargs in [
        {"side": 0},
        {"price": 0},
        {"quantity": -1},
        {"timestamp": -1},
        {"timestamp": 0.2},
        {"execution_id": ""},
    ]:
        with pytest.raises(ValueError):
            replace(valid, **kwargs)
    assert Snapshot("A", 0, (), ()).mid is None
