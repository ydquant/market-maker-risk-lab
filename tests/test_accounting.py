from dataclasses import replace
from fractions import Fraction

import pytest
from hypothesis import given
from hypothesis import strategies as st

from mmrl.accounting import CashLedger, FuturesLedger, liquidation_value
from mmrl.core import Fill, Instrument, Side, Snapshot


def trade(key, side, quantity, price):
    return Fill(str(key), str(key), "mm", "A", side, price, quantity, 0, True)


def test_blueprint_cash_fixture():
    ledger = CashLedger(100_000, {"A": Instrument("A", 100)})
    ledger.apply(trade(1, Side.BUY, 2, 99), 20)
    assert ledger.cash == 80_180
    assert ledger.equity({"A": Fraction(100)}) == 100_180
    ledger.apply(trade(2, Side.SELL, 1, 101), 10)
    assert ledger.cash == 90_270
    assert ledger.equity({"A": Fraction(100)}) == 100_270
    assert ledger.equity({"A": Fraction(98)}) == 100_070


def test_idempotence_rebate_and_missing_borrow_permission():
    ledger = CashLedger(1000, {"A": Instrument("A")})
    fill = trade(1, Side.BUY, 1, 100)
    assert ledger.apply(fill, -1)
    assert not ledger.apply(fill, -1)
    assert ledger.cash == 901 and ledger.fees == -1
    with pytest.raises(ValueError):
        ledger.apply(replace(fill, quantity=2), -1)
    with pytest.raises(ValueError):
        ledger.apply(trade(2, Side.SELL, 2, 100))
    with pytest.raises(ValueError):
        ledger.apply(trade(3, Side.BUY, 1, 100), 0.5)
    assert ledger.positions == {"A": 1}


@given(
    st.lists(
        st.tuples(
            st.sampled_from([Side.BUY, Side.SELL]),
            st.integers(1, 10),
            st.integers(1, 200),
            st.integers(-2, 4),
        ),
        min_size=1,
        max_size=30,
    )
)
def test_ledger_against_independent_integer_oracle(trades):
    ledger = CashLedger(100_000, {"A": Instrument("A", 3)}, allow_short=True)
    expected_cash, expected_position = 100_000, 0
    for i, (side, size, price, fee) in enumerate(trades):
        ledger.apply(trade(i, side, size, price), fee)
        expected_cash -= int(side) * size * price * 3 + fee
        expected_position += int(side) * size
    assert ledger.cash == expected_cash
    assert ledger.positions["A"] == expected_position
    assert ledger.equity({"A": Fraction(101, 2)}) == expected_cash + expected_position * Fraction(
        303, 2
    )


@pytest.mark.parametrize("position, expected", [(4, (595, 1)), (-4, (-410, -2)), (0, (0, 0))])
def test_liquidation_never_invents_depth(position, expected):
    snap = Snapshot("A", 0, ((100, 2), (99, 1)), ((102, 2),))
    # Tick value is two cents; a positive fee is charged on either side.
    assert liquidation_value(snap, position, 2, 1) == expected


def test_empty_liquidation():
    assert liquidation_value(Snapshot("A", 0, (), ()), 5, 1) == (0, 5)


def test_futures_partial_close_flip_and_settlement():
    ledger = FuturesLedger(Fraction(10_000), 5)
    ledger.trade(2, 100, 2)
    ledger.trade(2, 104)
    assert ledger.basis == 102
    assert ledger.equity(106) == 10_078
    ledger.trade(-1, 106, 1)
    assert ledger.cash == 10_017
    before = ledger.equity(107)
    ledger.settle(107)
    assert ledger.equity(107) == before
    assert ledger.basis == 107
    ledger.trade(-5, 108)
    assert ledger.position == -2 and ledger.basis == 108
    ledger.trade(2, 106)
    assert ledger.position == 0 and ledger.basis == 0
    ledger.settle(108)
    assert ledger.basis == 0


def test_futures_rejects_invalid_size_and_price():
    with pytest.raises(ValueError):
        FuturesLedger(Fraction(1000), 0)
    ledger = FuturesLedger(Fraction(1000), 1)
    with pytest.raises(ValueError):
        ledger.trade(1, 100, 0.5)
    for size, price in [(0, 100), (1.1, 100), (1, 0)]:
        with pytest.raises(ValueError):
            ledger.trade(size, price)


@given(
    st.lists(
        st.tuples(
            st.integers(-10, 10).filter(lambda q: q != 0), st.integers(100, 200), st.integers(-2, 5)
        ),
        min_size=1,
        max_size=30,
    )
)
def test_futures_value_matches_signed_trade_oracle(trades):
    ledger = FuturesLedger(Fraction(100_000), 7)
    mark = 137
    expected = 100_000
    for i, (quantity, price, fee) in enumerate(trades):
        ledger.trade(quantity, price, fee)
        expected += quantity * (mark - price) * 7 - fee
        assert ledger.equity(mark) == expected
        if i % 3 == 0:
            ledger.settle(mark)
            assert ledger.equity(mark) == expected
