"""Portfolio calculations use currency notionals and horizon-matched returns."""

from dataclasses import dataclass
from itertools import product

import numpy as np
from numpy.typing import ArrayLike, NDArray


def covariance_matrix(covariance: ArrayLike) -> NDArray[np.float64]:
    matrix = np.asarray(covariance, dtype=float)
    if matrix.ndim != 2 or matrix.shape[0] != matrix.shape[1] or not matrix.size:
        raise ValueError("Covariance must be a nonempty square matrix.")
    if not np.isfinite(matrix).all() or not np.allclose(matrix, matrix.T, atol=1e-12, rtol=0):
        raise ValueError("Covariance must be finite and symmetric.")
    if float(np.linalg.eigvalsh(matrix).min()) < -1e-10:
        raise ValueError("Covariance must be positive semidefinite.")
    return matrix


def portfolio_variance(notionals: ArrayLike, covariance: ArrayLike) -> float:
    matrix = covariance_matrix(covariance)
    x = np.asarray(notionals, dtype=float)
    if x.shape != (len(matrix),) or not np.isfinite(x).all():
        raise ValueError("Provide one finite notional for each instrument.")
    return max(0.0, float(x @ matrix @ x))


def marginal_penalty(
    notionals: ArrayLike, covariance: ArrayLike, changes: ArrayLike, risk_aversion: float
) -> float:
    matrix = covariance_matrix(covariance)
    x, dx = np.asarray(notionals, dtype=float), np.asarray(changes, dtype=float)
    portfolio_variance(x, matrix)
    portfolio_variance(dx, matrix)
    if not np.isfinite(risk_aversion) or risk_aversion < 0:
        raise ValueError("Risk aversion must be finite and nonnegative.")
    return risk_aversion * float(dx @ matrix @ x + 0.5 * dx @ matrix @ dx)


def robust_choice(payoffs: ArrayLike) -> int:
    """Rows are candidate policies; columns are development scenarios."""
    matrix = np.asarray(payoffs, dtype=float)
    if matrix.ndim != 2 or not matrix.size or not np.isfinite(matrix).all():
        raise ValueError("Provide a finite, nonempty candidate-by-scenario matrix.")
    return int(np.argmin(-matrix.min(axis=1)))


def net_hedge_targets(
    targets: ArrayLike, held: ArrayLike, pending: ArrayLike
) -> NDArray[np.float64]:
    target, current, outstanding = (
        np.asarray(targets, float),
        np.asarray(held, float),
        np.asarray(pending, float),
    )
    if (
        target.ndim != 2
        or current.shape != (target.shape[1],)
        or outstanding.shape != current.shape
        or not all(np.isfinite(a).all() for a in [target, current, outstanding])
    ):
        raise ValueError("Hedge targets must share instrument, venue and currency columns.")
    return np.asarray(target.sum(axis=0) - current - outstanding, float)


def interval_factor_risk(
    low: ArrayLike, high: ArrayLike, loadings: ArrayLike
) -> NDArray[np.float64]:
    """Maximum absolute linear factor exposure over an outstanding-order box."""
    lo, hi, factors = np.asarray(low, float), np.asarray(high, float), np.asarray(loadings, float)
    if (
        lo.ndim != 1
        or hi.shape != lo.shape
        or factors.ndim != 2
        or factors.shape[0] != len(lo)
        or np.any(lo > hi)
        or not all(np.isfinite(a).all() for a in [lo, hi, factors])
    ):
        raise ValueError("Invalid pending-exposure bounds or factor loadings.")
    lower = np.minimum(lo[:, None] * factors, hi[:, None] * factors).sum(axis=0)
    upper = np.maximum(lo[:, None] * factors, hi[:, None] * factors).sum(axis=0)
    return np.asarray(np.maximum(abs(lower), abs(upper)), dtype=float)


@dataclass(frozen=True)
class PortfolioAction:
    name: str
    delta: NDArray[np.float64]
    scenario_pnl: NDArray[np.float64]
    capital: float = 0.0
    hedge_capacity: float = 0.0
    buys: NDArray[np.float64] | None = None
    sells: NDArray[np.float64] | None = None


@dataclass(frozen=True)
class Allocation:
    names: tuple[str, ...]
    value: float
    exposure: NDArray[np.float64]
    scenario_pnl: NDArray[np.float64]


def allocate_actions(
    menus: list[list[PortfolioAction]],
    current: ArrayLike,
    pending_buys: ArrayLike,
    pending_sells: ArrayLike,
    factors: ArrayLike,
    factor_limits: ArrayLike,
    gross_limit: float,
    capital: float,
    hedge_capacity: float,
    *,
    es_weight: float = 1.0,
    alpha: float = 0.975,
    probabilities: ArrayLike | None = None,
) -> Allocation:
    """Enumerate a finite joint action menu under shared capital and factor bounds.

    Scenario P&L is additive across actions under the supplied scenario model.
    The execution simulator must still clear all selected orders jointly.
    """
    from mmrl.evaluation import expected_shortfall

    x = np.asarray(current, float)
    buys, sells = np.asarray(pending_buys, float), np.asarray(pending_sells, float)
    f, limits = np.asarray(factors, float), np.asarray(factor_limits, float)
    interval_factor_risk(x - sells, x + buys, f)
    if (
        buys.shape != x.shape
        or sells.shape != x.shape
        or limits.shape != (f.shape[1],)
        or min(gross_limit, capital, hedge_capacity, es_weight) < 0
        or not 0 <= alpha < 1
        or not np.isfinite([gross_limit, capital, hedge_capacity, es_weight]).all()
        or np.any(limits < 0)
        or not np.isfinite(limits).all()
        or np.any(buys < 0)
        or np.any(sells < 0)
        or not menus
        or any(not m for m in menus)
    ):
        raise ValueError("Invalid portfolio budgets or action menus.")
    if np.prod([len(m) for m in menus]) > 100_000:
        raise ValueError("Action menu is too large for exact enumeration.")
    count = len(menus[0][0].scenario_pnl)
    if count < 1:
        raise ValueError("At least one scenario is required.")
    p = np.full(count, 1 / count) if probabilities is None else np.asarray(probabilities, float)
    if p.shape != (count,) or np.any(p < 0) or not np.isclose(p.sum(), 1):
        raise ValueError("Scenario probabilities must sum to one.")
    for action in [a for menu in menus for a in menu]:
        if (
            action.delta.shape != x.shape
            or action.scenario_pnl.shape != (count,)
            or not np.isfinite(action.delta).all()
            or not np.isfinite(action.scenario_pnl).all()
            or min(action.capital, action.hedge_capacity) < 0
            or not np.isfinite([action.capital, action.hedge_capacity]).all()
        ):
            raise ValueError("Action dimensions or costs are invalid.")
        for bound in [action.buys, action.sells]:
            if bound is not None and (
                bound.shape != x.shape or np.any(bound < 0) or not np.isfinite(bound).all()
            ):
                raise ValueError("Additional order bounds must be finite and nonnegative.")
    best: Allocation | None = None
    for actions in product(*menus):
        exposure = x + sum((a.delta for a in actions), start=np.zeros_like(x))
        lo = (
            exposure
            - sells
            - sum((a.sells for a in actions if a.sells is not None), start=np.zeros_like(x))
        )
        hi = (
            exposure
            + buys
            + sum((a.buys for a in actions if a.buys is not None), start=np.zeros_like(x))
        )
        if np.maximum(abs(lo), abs(hi)).sum() > gross_limit:
            continue
        if np.any(interval_factor_risk(lo, hi, f) > limits):
            continue
        if sum(a.capital for a in actions) > capital:
            continue
        if sum(a.hedge_capacity for a in actions) > hedge_capacity:
            continue
        pnl = sum((a.scenario_pnl for a in actions), start=np.zeros(count))
        # Weighted ES minimises the standard hinge representation at a scenario loss.
        losses = -pnl
        if probabilities is None:
            tail = expected_shortfall(losses, alpha)
        else:
            tail = min(float(z + p @ np.maximum(losses - z, 0) / (1 - alpha)) for z in losses)
        value = float(p @ pnl - es_weight * tail)
        if best is None or value > best.value:
            best = Allocation(tuple(a.name for a in actions), value, exposure, pnl)
    if best is None:
        raise ValueError("No feasible allocation; block new risk and invoke the reduction policy.")
    return best
