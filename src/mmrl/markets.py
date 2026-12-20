"""Synthetic scenarios with explicit, testable sources of model misspecification."""

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray


@dataclass(frozen=True)
class MarketPath:
    innovations: NDArray[np.float64]
    depth: NDArray[np.float64]
    delay: NDArray[np.float64]
    flow_bias: NDArray[np.float64]


def equicorrelation_root(instruments: int, correlation: float) -> NDArray[np.float64]:
    """The unique symmetric PSD root, without a platform-dependent eigenbasis.

    Repeated eigenvalues allow LAPACK to rotate or flip eigenvectors. That leaves
    covariance intact but changes seeded paths and finite scenario menus.
    """
    if (
        type(instruments) is not int
        or instruments < 1
        or not math.isfinite(correlation)
        or not -1 <= correlation <= 1
        or (instruments > 1 and correlation < -1 / (instruments - 1))
    ):
        raise ValueError("The requested cross-instrument correlation is not feasible.")
    if instruments == 1:
        return np.ones((1, 1))
    orthogonal = math.sqrt(1 - correlation)
    common = math.sqrt(max(0, 1 + (instruments - 1) * correlation))
    root: NDArray[np.float64] = orthogonal * np.eye(instruments) + np.full(
        (instruments, instruments), (common - orthogonal) / instruments
    )
    return root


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
    root = equicorrelation_root(instruments, correlation)
    rng = np.random.default_rng(seed)
    noise = (
        rng.normal(size=(steps, instruments))
        if family != "jump"
        else (rng.standard_t(5, size=(steps, instruments)) / np.sqrt(5 / 3))
    )
    innovations = noise @ root.T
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
