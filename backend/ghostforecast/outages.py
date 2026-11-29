import hashlib
import json
import math
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from enum import StrEnum

from .data import HOUR, DemoDataset
from .diagnostics import SignedErrors, summarize_signed_errors
from .evaluation import BaselineRun, FoldResult, ForecastPoint, evaluate_model
from .models import ForecastAdapter
from .scenarios import MAE_TOLERANCE_MULTIPLIER, MatchedComparison, compare_errors


class InputOutagePreset(StrEnum):
    NONE = "none"
    RECENT_6H = "recent_6h"
    RECENT_24H = "recent_24h"
    WEEKLY_REFERENCE_24H = "weekly_reference_24h"


@dataclass(frozen=True)
class OutageConfig:
    preset: InputOutagePreset
    duration_hours: int
    end_hours_before_cutoff: int
    scenario_id: str = "historical_input_outage"
    version: int = 1
    fill_policy: str = "last_observed_value_before_window"
    mae_tolerance_multiplier: float = MAE_TOLERANCE_MULTIPLIER


OUTAGE_CONFIGS = {
    preset: OutageConfig(preset, duration, end_age)
    for preset, duration, end_age in (
        (InputOutagePreset.NONE, 0, 0),
        (InputOutagePreset.RECENT_6H, 6, 0),
        (InputOutagePreset.RECENT_24H, 24, 0),
        (InputOutagePreset.WEEKLY_REFERENCE_24H, 24, 143),
    )
}
SCHEMA_VERSION = 1


class InsufficientOutageHistory(ValueError):
    pass


@dataclass(frozen=True)
class HistoricalInputPoint:
    timestamp_at: datetime
    observed_mw: float
    input_mw: float
    masked: bool


@dataclass(frozen=True)
class OutagePoint(ForecastPoint):
    corrupted_forecast_mw: float


@dataclass(frozen=True)
class OutageFold:
    issue_at: datetime
    train_end_at: datetime
    comparison: MatchedComparison
    points: tuple[OutagePoint, ...]
    history: tuple[HistoricalInputPoint, ...]


@dataclass(frozen=True)
class HistoricalOutageRun:
    schema_version: int
    run_id: str
    baseline_run_id: str
    config: OutageConfig
    fold_count: int
    summary: MatchedComparison
    clean_signed_errors: SignedErrors
    corrupted_signed_errors: SignedErrors
    within_tolerance: bool
    folds: tuple[OutageFold, ...]


def corrupt_history(
    history: Sequence[float], cutoff: datetime, config: OutageConfig,
) -> tuple[Sequence[float], tuple[HistoricalInputPoint, ...]]:
    if config.duration_hours == 0:
        return history, ()

    stop = len(history) - config.end_hours_before_cutoff
    start = stop - config.duration_hours
    if start < 1 or not math.isfinite(history[start - 1]):
        raise InsufficientOutageHistory("No valid observation before the outage window for forward fill.")

    donor = history[start - 1]
    corrupted = list(history)
    corrupted[start:stop] = [donor] * config.duration_hours
    evidence = tuple(
        HistoricalInputPoint(cutoff - (len(history) - 1 - index) * HOUR, history[index], donor, index >= start)
        for index in range(start - 1, stop)
    )
    return corrupted, evidence


def evaluate_outage_forecasts(
    dataset: DemoDataset, adapter: ForecastAdapter, baseline: BaselineRun, config: OutageConfig,
) -> tuple[tuple[FoldResult, ...], dict[datetime, tuple[HistoricalInputPoint, ...]]]:
    if config.duration_hours == 0:
        return baseline.folds, {}

    evidence = {}

    def transform_history(history: Sequence[float], cutoff: datetime) -> Sequence[float]:
        corrupted, evidence[cutoff] = corrupt_history(history, cutoff, config)
        return corrupted

    folds = evaluate_model(
        dataset.observations, adapter, [fold.issue_at for fold in baseline.folds],
        transform_history=transform_history,
    )
    return folds, evidence


def historical_outage_run_id(baseline_run_id: str, config: OutageConfig) -> str:
    identity = {
        "baseline_run_id": baseline_run_id,
        "schema_version": SCHEMA_VERSION,
        "config": asdict(config),
    }
    return hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()


def score_historical_outage(
    baseline: BaselineRun, config: OutageConfig, forecasts: Sequence[FoldResult],
    evidence: dict[datetime, tuple[HistoricalInputPoint, ...]],
) -> HistoricalOutageRun:
    folds = []
    all_clean_errors = []
    all_corrupted_errors = []
    for clean, corrupted in zip(baseline.folds, forecasts, strict=True):
        if (clean.issue_at, clean.train_end_at) != (corrupted.issue_at, corrupted.train_end_at):
            raise ValueError("Historical outage scoring requires identical origins and information cutoffs.")

        points = []
        for before, after in zip(clean.points, corrupted.points, strict=True):
            if (before.lead_hour, before.target_at, before.actual_mw) != (
                after.lead_hour, after.target_at, after.actual_mw,
            ):
                raise ValueError("Historical outage scoring requires identical observed targets.")
            points.append(OutagePoint(
                before.lead_hour, before.target_at, before.actual_mw, before.forecast_mw, after.forecast_mw,
            ))

        clean_errors = [point.forecast_mw - point.actual_mw for point in points]
        corrupted_errors = [point.corrupted_forecast_mw - point.actual_mw for point in points]
        all_clean_errors.extend(clean_errors)
        all_corrupted_errors.extend(corrupted_errors)
        folds.append(OutageFold(
            clean.issue_at, clean.train_end_at, compare_errors(clean_errors, corrupted_errors, len(points)),
            tuple(points), evidence.get(clean.train_end_at, ()),
        ))

    summary = compare_errors(all_clean_errors, all_corrupted_errors, len(all_clean_errors))
    return HistoricalOutageRun(
        SCHEMA_VERSION, historical_outage_run_id(baseline.run_id, config), baseline.run_id, config,
        len(folds), summary, summarize_signed_errors(all_clean_errors), summarize_signed_errors(all_corrupted_errors),
        summary.stressed_mae_mw <= config.mae_tolerance_multiplier * summary.clean_mae_mw, tuple(folds),
    )
