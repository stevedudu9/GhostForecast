import hashlib
import json
import math
from bisect import bisect_right
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta, timezone
from importlib.metadata import version

from .chronos_model import DEPENDENCIES as CHRONOS_DEPENDENCIES
from .data import HOUR, DatasetMetadata, DemoDataset, Observation
from .models import MODEL_ADAPTERS, ForecastAdapter, ModelId

SCHEMA_VERSION = 1
METHOD_VERSION = 1
MIN_HISTORY_HOURS = 8 * 7 * 24


@dataclass(frozen=True)
class BaselineConfig:
    model_id: str = "seasonal_naive"
    season_hours: int = 168
    horizon_hours: int = 24
    step_hours: int = 24
    availability_lag_hours: int = 1
    seed: int = 42


CONFIG = BaselineConfig()
FINAL_ORIGINS = tuple(
    datetime(2024, 11, 25, tzinfo=timezone.utc) + timedelta(hours=index * CONFIG.step_hours)
    for index in range(28)
)


@dataclass(frozen=True)
class ForecastPoint:
    lead_hour: int
    target_at: datetime
    actual_mw: float
    forecast_mw: float


@dataclass(frozen=True)
class FoldResult:
    issue_at: datetime
    train_end_at: datetime
    mae_mw: float
    points: tuple[ForecastPoint, ...]


@dataclass(frozen=True)
class RunSummary:
    mae_mw: float
    score_count: int
    fold_count: int


@dataclass(frozen=True)
class BaselineRun:
    schema_version: int
    run_id: str
    dataset: DatasetMetadata
    config: BaselineConfig
    summary: RunSummary
    folds: tuple[FoldResult, ...]


class ModelFitError(RuntimeError):
    def __init__(self, issue_at: datetime, completed_score_count: int) -> None:
        super().__init__(f"Forecast evaluation failed at {issue_at.isoformat()}")
        self.issue_at = issue_at
        self.completed_score_count = completed_score_count


class InsufficientHistoryError(ValueError):
    def __init__(self, issue_at: datetime, completed_score_count: int) -> None:
        super().__init__(f"Incomplete available history for issue {issue_at.isoformat()}")
        self.issue_at = issue_at
        self.completed_score_count = completed_score_count


def summarize(folds: Sequence[FoldResult]) -> RunSummary:
    score_count = sum(len(fold.points) for fold in folds)
    errors = (
        abs(point.actual_mw - point.forecast_mw)
        for fold in folds
        for point in fold.points
    )
    return RunSummary(math.fsum(errors) / score_count, score_count, len(folds))


def evaluate_baseline(
    observations: Sequence[Observation], origins: Sequence[datetime] = FINAL_ORIGINS
) -> tuple[FoldResult, ...]:
    return evaluate_model(observations, MODEL_ADAPTERS[ModelId.SEASONAL_NAIVE], origins)


def evaluate_model(
    observations: Sequence[Observation], adapter: ForecastAdapter,
    origins: Sequence[datetime] = FINAL_ORIGINS,
    *, transform_history: Callable[[Sequence[float], datetime], Sequence[float]] | None = None,
) -> tuple[FoldResult, ...]:
    timestamps = [observation.timestamp for observation in observations]
    values = [observation.demand_mw for observation in observations]
    actuals = dict(zip(timestamps, values, strict=True))
    folds = []

    for issue in origins:
        train_end = issue - CONFIG.availability_lag_hours * HOUR
        train_count = bisect_right(timestamps, train_end)
        if train_count < MIN_HISTORY_HOURS or timestamps[train_count - 1] != train_end:
            raise InsufficientHistoryError(issue, len(folds) * CONFIG.horizon_hours)

        # Step one reaches the issue boundary. Scored lead one is the next hour.
        try:
            history = values[:train_count]
            if transform_history is not None:
                history = transform_history(history, train_end)
            forecast = adapter.predict(
                history, CONFIG.horizon_hours + CONFIG.availability_lag_hours, history_end=train_end,
            )
        except Exception as error:
            raise ModelFitError(issue, len(folds) * CONFIG.horizon_hours) from error
        points = []
        for lead, prediction in enumerate(forecast[CONFIG.availability_lag_hours:], start=1):
            target = issue + lead * HOUR
            points.append(ForecastPoint(lead, target, actuals[target], float(prediction)))

        mae = math.fsum(abs(point.actual_mw - point.forecast_mw) for point in points) / len(points)
        folds.append(FoldResult(issue, train_end, mae, tuple(points)))

    return tuple(folds)


def run_demo_baseline(dataset: DemoDataset) -> BaselineRun:
    return run_demo_model(dataset, ModelId.SEASONAL_NAIVE)


def run_demo_model(dataset: DemoDataset, model_id: ModelId) -> BaselineRun:
    adapter = MODEL_ADAPTERS[model_id]
    config = replace(CONFIG, model_id=model_id.value, season_hours=adapter.season_hours)
    folds = evaluate_model(dataset.observations, adapter)
    return BaselineRun(
        SCHEMA_VERSION, model_run_id(dataset, model_id), dataset.metadata, config, summarize(folds), folds,
    )


def model_run_id(
    dataset: DemoDataset, model_id: ModelId, *, origins: Sequence[datetime] = FINAL_ORIGINS,
) -> str:
    adapter = MODEL_ADAPTERS[model_id]
    config = replace(CONFIG, model_id=model_id.value, season_hours=adapter.season_hours)
    identity = {
        "schema_version": SCHEMA_VERSION,
        "method_version": METHOD_VERSION,
        "dataset_sha256": dataset.metadata.sha256,
        "config": asdict(config),
        "origins": [issue.isoformat() for issue in origins],
        "dependencies": {package: version(package) for package in ("numpy", "statsforecast")},
    }
    if model_id != ModelId.SEASONAL_NAIVE:
        identity["model_settings"] = dict(adapter.settings)
        identity["fit_protocol"] = {"blas_threads": 1, "scipy": version("scipy"), "coreforecast": version("coreforecast")}
    if model_id == ModelId.LIGHTGBM:
        identity["dependencies"]["lightgbm"] = version("lightgbm")
    if model_id == ModelId.CHRONOS_BOLT:
        identity["dependencies"].update(CHRONOS_DEPENDENCIES)
    return hashlib.sha256(json.dumps(identity, sort_keys=True).encode("utf-8")).hexdigest()
