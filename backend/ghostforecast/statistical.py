"""Unit-independent scoring primitives for saved and live analyses."""

from collections.abc import Sequence
from fractions import Fraction
from math import ceil, isfinite

NOMINAL_LEVEL = Fraction(9, 10)
ALPHA = float(1 - NOMINAL_LEVEL)
NOMINAL_PERCENT = float(100 * NOMINAL_LEVEL)
MAE_TOLERANCE_MULTIPLIER = 1.25


def residual_quantile(residuals: Sequence[float]) -> tuple[int, float]:
    rank = ceil((len(residuals) + 1) * NOMINAL_LEVEL)
    if rank > len(residuals) or any(not isfinite(error) or error < 0 for error in residuals):
        raise ValueError("A finite conformal radius requires enough valid absolute residuals.")
    return rank, sorted(residuals)[rank - 1]


def interval_components(forecast: float, radius: float, target: float) -> tuple[float, float, bool, float, float]:
    lower, upper = forecast - radius, forecast + radius
    if radius < 0 or not all(isfinite(value) for value in (lower, upper, target)):
        raise ValueError("Interval scoring requires finite bounds and targets.")
    width = 2 * radius
    distance = max(lower - target, target - upper, 0.0)
    return lower, upper, lower <= target <= upper, width, width + (2 / ALPHA) * distance


def increased_target(target: float, severity_percent: float) -> float:
    return target * (100 + severity_percent) / 100


def forward_fill_window(history: Sequence[float], start: int, stop: int) -> list[float]:
    if not 1 <= start < stop <= len(history) or not isfinite(history[start - 1]):
        raise ValueError("No valid observation before the outage window for forward fill.")
    filled = list(history)
    filled[start:stop] = [history[start - 1]] * (stop - start)
    return filled
