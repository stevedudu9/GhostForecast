from dataclasses import dataclass, replace
from datetime import datetime
from math import fsum, isfinite
from time import perf_counter
from typing import Literal

from .calibration import ALPHA, EXPECTED_RESIDUALS, NOMINAL_PERCENT, CalibrationResult
from .comparison import EXPECTED_SCORES
from .data import HOUR
from .evaluation import CONFIG, FINAL_ORIGINS, BaselineRun
from .outages import HistoricalOutageRun, OutagePoint
from .scenarios import OutcomeShockRun, ShockPoint

IntervalRun = BaselineRun | OutcomeShockRun | HistoricalOutageRun


@dataclass(frozen=True)
class IntervalMetrics:
    score_count: int
    covered_count: int
    coverage_percent: float
    coverage_deficit_pp: float
    mean_width_mw: float
    mean_winkler_mw: float


@dataclass(frozen=True)
class IntervalPoint:
    lead_hour: int
    target_at: datetime
    lower_mw: float
    upper_mw: float
    scoring_target_mw: float
    covered: bool
    width_mw: float
    winkler_mw: float


@dataclass(frozen=True)
class IntervalFold:
    issue_at: datetime
    metrics: IntervalMetrics
    points: tuple[IntervalPoint, ...]


@dataclass(frozen=True)
class IntervalEvaluation:
    status: Literal["ready", "not_run", "unavailable"]
    nominal_percent: float = NOMINAL_PERCENT
    expected_score_count: int = EXPECTED_SCORES
    expected_calibration_residuals: int = EXPECTED_RESIDUALS
    reason: str | None = None
    point_run_id: str | None = None
    calibration_run_id: str | None = None
    calibration_residual_count: int = 0
    calibration_evaluation_ms: float | None = None
    calibration_failed_issue_at: datetime | None = None
    scoring_ms: float | None = None
    metrics: IntervalMetrics | None = None
    folds: tuple[IntervalFold, ...] = ()


def score_interval(
    lead: int, target_at: datetime, forecast: float, radius: float, target: float,
) -> IntervalPoint:
    lower, upper = forecast - radius, forecast + radius
    if radius < 0 or not all(isfinite(value) for value in (lower, upper, target)):
        raise ValueError("Interval scoring requires finite bounds and targets.")
    width = 2 * radius
    distance = max(lower - target, target - upper, 0.0)
    return IntervalPoint(lead, target_at, lower, upper, target, lower <= target <= upper, width, width + (2 / ALPHA) * distance)


def summarize_intervals(points: tuple[IntervalPoint, ...]) -> IntervalMetrics:
    length = len(points)
    covered = sum(point.covered for point in points)
    coverage = 100 * covered / length
    return IntervalMetrics(
        length, covered, coverage, max(0, NOMINAL_PERCENT - coverage),
        fsum(point.width_mw for point in points) / length,
        fsum(point.winkler_mw for point in points) / length,
    )


def evaluate_intervals(
    run: IntervalRun | None, calibration: CalibrationResult | None, *,
    point_status: Literal["ready", "not_run", "unavailable"] = "ready",
    point_reason: str | None = None, include_folds: bool = True,
) -> IntervalEvaluation:
    if run is None:
        status = "not_run" if point_status == "not_run" else "unavailable"
        return IntervalEvaluation(status, reason=point_reason or "A complete point forecast run is required.")
    if calibration is None:
        return IntervalEvaluation(
            "not_run", point_run_id=run.run_id, reason="Prepare the clean calibration benchmark for this model.",
        )
    execution = calibration.execution
    profile = calibration.profile
    if profile is None:
        return IntervalEvaluation(
            "unavailable", point_run_id=run.run_id, calibration_residual_count=execution.score_count,
            calibration_evaluation_ms=execution.evaluation_ms, calibration_failed_issue_at=execution.failed_issue_at,
            reason=execution.failure_reason or "The calibration residuals are incomplete.",
        )

    evaluation = IntervalEvaluation(
        "unavailable", point_run_id=run.run_id, calibration_run_id=profile.run_id,
        calibration_residual_count=profile.residual_count, calibration_evaluation_ms=execution.evaluation_ms,
    )
    if (
        tuple(fold.issue_at for fold in run.folds) != FINAL_ORIGINS
        or len(profile.leads) != CONFIG.horizon_hours or profile.residual_count != EXPECTED_RESIDUALS
    ):
        return replace(evaluation, reason="Interval metrics require the complete frozen calibration and final grids.")

    start = perf_counter()
    folds = []
    try:
        for fold in run.folds:
            if len(fold.points) != CONFIG.horizon_hours or fold.train_end_at != fold.issue_at - CONFIG.availability_lag_hours * HOUR:
                raise ValueError("The final interval score grid is incomplete or misaligned.")
            points = []
            for lead, point in enumerate(fold.points, 1):
                if point.lead_hour != lead or point.target_at != fold.issue_at + lead * HOUR:
                    raise ValueError("The final interval score grid is incomplete or misaligned.")
                forecast = point.corrupted_forecast_mw if isinstance(point, OutagePoint) else point.forecast_mw
                target = point.simulated_target_mw if isinstance(point, ShockPoint) else point.actual_mw
                radius = profile.leads[lead - 1].radius_mw
                points.append(score_interval(lead, point.target_at, forecast, radius, target))
            scored = tuple(points)
            folds.append(IntervalFold(fold.issue_at, summarize_intervals(scored), scored))
    except ValueError as error:
        return replace(evaluation, reason=str(error))

    summary = summarize_intervals(tuple(point for fold in folds for point in fold.points))
    return replace(
        evaluation, status="ready", scoring_ms=(perf_counter() - start) * 1000, metrics=summary,
        folds=tuple(folds) if include_folds else (),
    )
