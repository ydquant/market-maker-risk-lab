"""Portfolio calculations use currency notionals and horizon-matched returns."""

import numpy as np
from numpy.typing import ArrayLike, NDArray


def covariance_matrix(covariance: ArrayLike) -> NDArray[np.float64]:
    matrix = np.asarray(covariance, dtype=float)
    if matrix.ndim != 2 or matrix.shape[0] != matrix.shape[1] or not matrix.size:
        raise ValueError("Covariance must be a nonempty square matrix.")
    if not np.isfinite(matrix).all() or not np.allclose(matrix, matrix.T, atol=1e-12):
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
