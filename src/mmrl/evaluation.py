"""Metrics operate on sessions or episodes, never independent-looking fills."""

import numpy as np
from numpy.typing import ArrayLike, NDArray


def sample_vector(values: ArrayLike) -> NDArray[np.float64]:
    data = np.asarray(values, dtype=float)
    if data.ndim != 1 or not len(data) or not np.isfinite(data).all():
        raise ValueError("Provide a nonempty finite vector.")
    return data


def expected_shortfall(losses: ArrayLike, alpha: float = 0.975) -> float:
    """Empirical ES integrates the worst tail, including its fractional boundary."""
    data = np.sort(sample_vector(losses))[::-1]
    if not 0 <= alpha < 1:
        raise ValueError("Alpha must lie in [0, 1).")
    mass = len(data) * (1 - alpha)
    count = int(mass)
    tail = float(data[:count].sum())
    if count < len(data):
        tail += (mass - count) * data[count]
    return tail / mass


def maximum_drawdown(equity: ArrayLike) -> float:
    data = sample_vector(equity)
    return float(np.max(np.maximum.accumulate(data) - data))


def paired_interval(
    candidate: ArrayLike, baseline: ArrayLike, seed: int = 42, resamples: int = 2000
) -> tuple[float, float, float]:
    a, b = sample_vector(candidate), sample_vector(baseline)
    if a.shape != b.shape or len(a) < 2 or resamples < 1:
        raise ValueError("At least two matched sessions and positive resamples are needed.")
    delta = a - b
    rng = np.random.default_rng(seed)
    means = np.mean(rng.choice(delta, size=(resamples, len(delta)), replace=True), axis=1)
    low, high = np.quantile(means, [0.025, 0.975])
    return float(delta.mean()), float(low), float(high)


def purged_split(
    times: ArrayLike, label_ends: ArrayLike, cutoff: int
) -> tuple[NDArray[np.int64], NDArray[np.int64]]:
    starts, ends = sample_vector(times), sample_vector(label_ends)
    if starts.shape != ends.shape or np.any(ends < starts) or np.any(np.diff(starts) < 0):
        raise ValueError("Times must be sorted and labels cannot end before they start.")
    return (np.flatnonzero((starts < cutoff) & (ends < cutoff)), np.flatnonzero(starts >= cutoff))
