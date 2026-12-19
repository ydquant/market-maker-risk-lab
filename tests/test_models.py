import itertools
import math

import numpy as np
import pytest

from mmrl.models import (
    any_fill_probability,
    avellaneda_stoikov,
    inventory_hjb,
    minimum_variance_hedge,
    queue_fill,
)
from mmrl.portfolio import marginal_penalty, portfolio_variance, robust_choice


def test_as_closed_form_limits_and_inventory_sign():
    centre, spread = avellaneda_stoikov(100, 2, 4, 3, 0.1, 2)
    assert centre == pytest.approx(97.6)
    assert spread == pytest.approx(1.2 + 20 * math.log1p(0.05))
    assert avellaneda_stoikov(100, -2, 4, 3, 0.1, 2)[0] == pytest.approx(102.4)
    assert avellaneda_stoikov(100, 9, 4, 3, 0, 2) == (100, 1)
    assert avellaneda_stoikov(100, 2, 4, 3, 1e-12, 2)[1] == pytest.approx(1, abs=1e-9)


@pytest.mark.parametrize(
    "args",
    [
        (100, 0, -1, 1, 1, 1),
        (100, 0, 1, -1, 1, 1),
        (100, 0, 1, 1, -1, 1),
        (100, 0, 1, 1, 1, 0),
        (math.nan, 0, 1, 1, 1, 1),
    ],
)
def test_as_invalid_inputs(args):
    with pytest.raises(ValueError):
        avellaneda_stoikov(*args)


def test_hjb_one_step_against_independent_action_enumeration():
    distances = [0.0, 0.5, 1.0, 2.0]
    solution = inventory_hjb(1, 1, 0.1, distances, terminal_penalty=0.4, penalty=0.2)
    for j, q in enumerate([-1, 0, 1]):
        choices = []
        for bid, ask in itertools.product(distances, repeat=2):
            value = -0.4 * q**2 + 0.1 * (-0.2 * q**2)
            if q < 1:
                value += 0.1 * math.exp(-bid) * (bid - 0.4 * (q + 1) ** 2 + 0.4 * q**2)
            if q > -1:
                value += 0.1 * math.exp(-ask) * (ask - 0.4 * (q - 1) ** 2 + 0.4 * q**2)
            choices.append(value)
        assert solution.values[0, j] == pytest.approx(max(choices))
    assert np.isnan(solution.bid_distance[0, -1])
    assert np.isnan(solution.ask_distance[0, 0])


def test_hjb_symmetry_and_time_refinement():
    a = inventory_hjb(3, 100, 1, [0, 0.5, 1, 2, 4])
    b = inventory_hjb(3, 200, 1, [0, 0.5, 1, 2, 4])
    c = inventory_hjb(3, 400, 1, [0, 0.5, 1, 2, 4])
    np.testing.assert_allclose(a.values[0], a.values[0, ::-1])
    assert np.max(abs(b.values[0] - c.values[0])) < np.max(abs(a.values[0] - b.values[0]))
    zero = inventory_hjb(1, 2, 0, [0, 1])
    np.testing.assert_allclose(zero.values[0], zero.values[-1])


@pytest.mark.parametrize(
    "kwargs",
    [
        {"limit": 0},
        {"steps": 0},
        {"horizon": -1},
        {"arrival": -1},
        {"k": 0},
        {"penalty": -1},
        {"distances": []},
        {"distances": [-1]},
        {"distances": [math.inf]},
        {"steps": 1, "horizon": 2},
    ],
)
def test_hjb_invalid_inputs(kwargs):
    args = dict(limit=1, steps=10, horizon=1, distances=[0, 1])
    args.update(kwargs)
    with pytest.raises(ValueError):
        inventory_hjb(**args)


def test_hedge_and_queue_formulas():
    assert minimum_variance_hedge(10, 4, 8) == -5
    assert minimum_variance_hedge(10, -4, 8) == 5
    with pytest.raises(ValueError):
        minimum_variance_hedge(1, 1, 0)
    assert queue_fill(7, 5, 4) == 2
    assert queue_fill(20, 5, 4) == 4
    assert queue_fill(2, 5, 4) == 0
    with pytest.raises(ValueError):
        queue_fill(-1, 0, 1)
    assert any_fill_probability(0, 10) == 0
    assert any_fill_probability(1e-12, 1) == pytest.approx(1e-12)
    assert any_fill_probability(2, 1) == pytest.approx(1 - math.exp(-2))
    with pytest.raises(ValueError):
        any_fill_probability(-1, 1)


def test_portfolio_covariance_and_exact_increment():
    cov = np.array([[2, 1], [1, 2]])
    assert portfolio_variance([1, 1], cov) == 6
    assert portfolio_variance([1, -1], cov) == 2
    x, dx = np.array([3, -1]), np.array([1, 2])
    expected = 0.2 * (portfolio_variance(x + dx, cov) - portfolio_variance(x, cov)) / 2
    assert marginal_penalty(x, cov, dx, 0.2) == pytest.approx(expected)
    assert robust_choice([[10, -50], [3, 2], [4, -1]]) == 1
    assert robust_choice([[1], [2]]) == 1


@pytest.mark.parametrize(
    "cov", [[], [1, 2], [[1, 2, 3]], [[1, 2], [2, 1]], [[1, 0], [1, 1]], [[math.nan]]]
)
def test_invalid_covariance(cov):
    with pytest.raises(ValueError):
        portfolio_variance([1], cov)


def test_invalid_portfolio_inputs():
    with pytest.raises(ValueError):
        portfolio_variance([1, 2], [[1]])
    with pytest.raises(ValueError):
        marginal_penalty([1], [[1]], [1], -1)
    for payoffs in [[], [1, 2], [[math.nan]]]:
        with pytest.raises(ValueError):
            robust_choice(payoffs)
