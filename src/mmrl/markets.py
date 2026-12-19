"""Synthetic scenarios with explicit, testable sources of model misspecification."""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray


@dataclass(frozen=True)
class MarketPath:
    innovations: NDArray[np.float64]
    depth: NDArray[np.float64]
    delay: NDArray[np.float64]
    flow_bias: NDArray[np.float64]


def generate_path(
    seed: int,
    steps: int,
    instruments: int,
    correlation: float,
    family: str = "clustered",
    coupled: bool = True,
) -> MarketPath:
    if steps < 1 or instruments < 1 or family not in {"clustered", "jump", "thin"}:
        raise ValueError("Invalid synthetic scenario.")
    matrix = np.full((instruments, instruments), correlation)
    np.fill_diagonal(matrix, 1)
    eigenvalues, vectors = np.linalg.eigh(matrix)
    if eigenvalues.min() < -1e-10:
        raise ValueError("The requested cross-instrument correlation is not feasible.")
    rng = np.random.default_rng(seed)
    noise = (
        rng.normal(size=(steps, instruments))
        if family != "jump"
        else (rng.standard_t(5, size=(steps, instruments)) / np.sqrt(5 / 3))
    )
    innovations = noise @ (vectors @ np.diag(np.sqrt(np.maximum(eigenvalues, 0)))).T
    stress, bias = np.zeros(steps), np.zeros(steps)
    for i in range(1, steps):
        stress[i] = 0.97 * stress[i - 1] + 0.24 * rng.normal()
        bias[i] = 0.9 * bias[i - 1] + 0.2 * rng.normal()
    depth = np.clip(np.exp(-0.6 * stress), 0.08, 5)
    delay = np.clip(np.exp(0.6 * stress), 0.1, 15)
    if not coupled and steps > 1:
        depth = np.roll(depth, max(1, steps // 2))
    innovations *= np.sqrt(np.clip(np.exp(0.4 * stress[:, None]), 0.1, 10))
    if family == "jump":
        innovations += (rng.random((steps, instruments)) < 0.005) * rng.normal(
            0, 8, size=(steps, instruments)
        )
    if family == "thin":
        depth *= 0.25
        delay *= 2
    return MarketPath(innovations, depth, delay, np.tanh(bias))
