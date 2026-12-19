from fractions import Fraction

import numpy as np
import pytest

from mmrl.accounting import CashLedger
from mmrl.core import Instrument, Side
from mmrl.evaluation import expected_shortfall, maximum_drawdown, paired_interval, purged_split
from mmrl.research import (
    HedgeCapacity,
    admit_inventory,
    joint_stress,
    recovery_probability,
    typed_intervention,
)
from mmrl.risk import Reservation, RiskBook


def test_pending_cancellations_keep_their_reservations():
    ledger = CashLedger(10_000, {"A": Instrument("A")}, allow_short=True)
    risk = RiskBook(ledger, 3, 100_000)
    order = Reservation("A", Side.BUY, 100, 2)
    assert risk.reserve("old", order, {"A": Fraction(100)}) is None
    assert risk.reserve("new", order, {"A": Fraction(100)}) == "inventory_limit"
    assert risk.extremes("A") == (0, 2)
    risk.reconcile("old", 0)
    assert risk.reserve("new", order, {"A": Fraction(100)}) is None
    with pytest.raises(ValueError):
        risk.reserve("new", order, {})
    with pytest.raises(ValueError):
        risk.reconcile("new", 3)
    with pytest.raises(ValueError):
        risk.reconcile("new", -1)
    with pytest.raises(ValueError):
        risk.reconcile("new", 0.5)
    risk.reconcile("new", 1)
    assert risk.extremes("A") == (0, 1)


def test_cash_stock_and_shared_gross_limits():
    ledger = CashLedger(101, {"A": Instrument("A"), "B": Instrument("B")})
    risk = RiskBook(ledger, 10, 150, fee_per_unit=1)
    assert risk.check(Reservation("A", Side.SELL, 100, 1), {}) == "stock_unavailable"
    assert risk.check(Reservation("A", Side.BUY, 100, 2), {}) == "cash_unavailable"
    assert risk.reserve("a", Reservation("A", Side.BUY, 100, 1), {}) is None
    ledger.cash = 1000
    assert risk.check(Reservation("B", Side.BUY, 100, 1), {}) == "gross_limit"
    assert risk.check(Reservation("missing", Side.BUY, 100, 1), {}) == "invalid_order"
    with pytest.raises(ValueError):
        RiskBook(ledger, 0, 1000)


def test_risk_reduction_allowed_after_price_jump():
    ledger = CashLedger(10_000, {"A": Instrument("A")}, positions={"A": 3})
    risk = RiskBook(ledger, 5, 200)
    assert risk.check(Reservation("A", Side.SELL, 100, 1), {"A": Fraction(100)}) is None


@pytest.mark.parametrize(
    "args",
    [("A", Side.BUY, 100, 0), ("A", Side.BUY, 100, 1.5), ("A", 0, 100, 1), ("", Side.BUY, 100, 1)],
)
def test_invalid_reservation_units(args):
    with pytest.raises(ValueError):
        Reservation(*args)


def test_invalid_reserved_fee():
    ledger = CashLedger(1000, {"A": Instrument("A")})
    with pytest.raises(ValueError):
        RiskBook(ledger, 1, 1000, fee_per_unit=0.1)


def test_expected_shortfall_fractional_boundary_and_drawdown():
    assert expected_shortfall([1, 2, 3, 4], 0) == 2.5
    assert expected_shortfall([1, 2, 3, 4], 0.5) == 3.5
    assert expected_shortfall([1, 2, 3, 4], 0.625) == pytest.approx(11 / 3)
    assert expected_shortfall([1, 2, 3, 4], 0.99) == 4
    assert maximum_drawdown([10, 15, 11, 12, 8, 20]) == 7
    assert maximum_drawdown([1, 2, 3]) == 0
    assert paired_interval([2, 3, 4], [1, 2, 3]) == (1, 1, 1)


def test_purge_label_overlap():
    train, test = purged_split([0, 1, 2, 3], [0, 2, 3, 4], 3)
    np.testing.assert_array_equal(train, [0, 1])
    np.testing.assert_array_equal(test, [3])


@pytest.mark.parametrize(
    "call",
    [
        lambda: expected_shortfall([], 0.5),
        lambda: expected_shortfall([1], 1),
        lambda: expected_shortfall([[1]], 0.5),
        lambda: expected_shortfall([float("nan")]),
        lambda: paired_interval([1], [1]),
        lambda: paired_interval([1, 2], [1]),
        lambda: paired_interval([1, 2], [1, 2], resamples=0),
        lambda: purged_split([1, 0], [2, 2], 2),
        lambda: purged_split([1, 2], [0, 2], 2),
        lambda: purged_split([1, 2], [2], 2),
    ],
)
def test_invalid_statistical_inputs(call):
    with pytest.raises(ValueError):
        call()


def test_joint_stress_preserves_marginals():
    latency, depth = joint_stress(42, 1000)
    uncoupled_latency, uncoupled_depth = joint_stress(42, 1000, False)
    np.testing.assert_array_equal(latency, uncoupled_latency)
    np.testing.assert_array_equal(np.sort(depth), np.sort(uncoupled_depth))
    assert np.corrcoef(latency, depth)[0, 1] < -0.5
    assert abs(np.corrcoef(uncoupled_latency, uncoupled_depth)[0, 1]) < 0.15
    with pytest.raises(ValueError):
        joint_stress(1, 0)


def test_research_policy_components():
    assert admit_inventory(0.01, 50, 0.02, 100)
    assert not admit_inventory(0.03, 50, 0.02, 100)
    assert not admit_inventory(0.01, 150, 0.02, 100)
    intervention = typed_intervention(2, 3, 4, 1)
    assert intervention.extra_spread == 2
    assert intervention.size_multiplier == 0.25
    assert intervention.max_quote_age == 0.2
    assert intervention.inventory_multiplier == 0.5
    assert recovery_probability(1, 0) == 0
    capacity = HedgeCapacity(10, 5)
    assert capacity.shadow_cost(2, 3) == 1.2
    capacity.use(3)
    assert capacity.available == 2
    capacity.replenish(10, 2)
    assert capacity.available == 10
    for call in [
        lambda: admit_inventory(-0.1, 1, 0.1, 2),
        lambda: typed_intervention(-1, 0, 0, 0),
        lambda: HedgeCapacity(1, 2),
        lambda: capacity.use(11),
        lambda: capacity.replenish(-1, 1),
        lambda: capacity.shadow_cost(11, 1),
    ]:
        with pytest.raises(ValueError):
            call()
