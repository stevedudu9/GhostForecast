import hashlib
import json
import math
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from enum import IntEnum

from .evaluation import BaselineRun, ForecastPoint
from .statistical import MAE_TOLERANCE_MULTIPLIER, increased_target

SCHEMA_VERSION = 1
SCENARIO_VERSION = 1
FIRST_AFFECTED_LEAD = 7
LAST_AFFECTED_LEAD = 12


class OutcomeShockSeverity(IntEnum):
    ZERO = 0
    TEN = 10
    TWENTY_FIVE = 25


@dataclass(frozen=True)
class OutcomeShockConfig:
    severity_percent: int
    scenario_id: str = "outcome_shock"
    version: int = SCENARIO_VERSION
    first_affected_lead: int = FIRST_AFFECTED_LEAD
    last_affected_lead: int = LAST_AFFECTED_LEAD
    mae_tolerance_multiplier: float = MAE_TOLERANCE_MULTIPLIER


@dataclass(frozen=True)
class ShockPoint(ForecastPoint):
    simulated_target_mw: float
    target_changed: bool


@dataclass(frozen=True)
class MatchedComparison:
    clean_mae_mw: float
    stressed_mae_mw: float
    mae_change_mw: float
    degradation_percent: float | None
    score_count: int
    changed_target_count: int


@dataclass(frozen=True)
class ShockFold:
    issue_at: datetime
    train_end_at: datetime
    comparison: MatchedComparison
    points: tuple[ShockPoint, ...]


@dataclass(frozen=True)
class OutcomeShockRun:
    schema_version: int
    run_id: str
    baseline_run_id: str
    config: OutcomeShockConfig
    fold_count: int
    summary: MatchedComparison
    window_summary: MatchedComparison
    within_tolerance: bool
    folds: tuple[ShockFold, ...]


def _simulate_point(point: ForecastPoint, config: OutcomeShockConfig) -> ShockPoint:
    in_window = config.first_affected_lead <= point.lead_hour <= config.last_affected_lead
    changed = config.severity_percent != 0 and in_window
    target = (
        increased_target(point.actual_mw, config.severity_percent) if changed else point.actual_mw
    )
    return ShockPoint(point.lead_hour, point.target_at, point.actual_mw, point.forecast_mw, target, changed)


def compare_errors(
    clean_errors: Iterable[float], stressed_errors: Iterable[float], count: int, changed_target_count: int = 0,
) -> MatchedComparison:
    clean_mae = math.fsum(map(abs, clean_errors)) / count
    stressed_mae = math.fsum(map(abs, stressed_errors)) / count
    change = stressed_mae - clean_mae
    return MatchedComparison(
        clean_mae_mw=clean_mae,
        stressed_mae_mw=stressed_mae,
        mae_change_mw=change,
        degradation_percent=100 * change / clean_mae if clean_mae > 0 else None,
        score_count=count,
        changed_target_count=changed_target_count,
    )


def _compare(points: Sequence[ShockPoint]) -> MatchedComparison:
    return compare_errors(
        (point.actual_mw - point.forecast_mw for point in points),
        (point.simulated_target_mw - point.forecast_mw for point in points),
        len(points), sum(point.target_changed for point in points),
    )


def run_outcome_shock(baseline: BaselineRun, severity: OutcomeShockSeverity) -> OutcomeShockRun:
    config = OutcomeShockConfig(severity_percent=int(OutcomeShockSeverity(severity)))
    folds = []
    for fold in baseline.folds:
        points = tuple(_simulate_point(point, config) for point in fold.points)
        folds.append(ShockFold(fold.issue_at, fold.train_end_at, _compare(points), points))

    all_points = [point for fold in folds for point in fold.points]
    window_points = [
        point for point in all_points
        if config.first_affected_lead <= point.lead_hour <= config.last_affected_lead
    ]
    summary = _compare(all_points)
    identity = {
        "baseline_run_id": baseline.run_id,
        "schema_version": SCHEMA_VERSION,
        "config": asdict(config),
    }
    run_id = hashlib.sha256(json.dumps(identity, sort_keys=True).encode("utf-8")).hexdigest()
    return OutcomeShockRun(
        schema_version=SCHEMA_VERSION,
        run_id=run_id,
        baseline_run_id=baseline.run_id,
        config=config,
        fold_count=len(folds),
        summary=summary,
        window_summary=_compare(window_points),
        within_tolerance=summary.stressed_mae_mw <= config.mae_tolerance_multiplier * summary.clean_mae_mw,
        folds=tuple(folds),
    )
