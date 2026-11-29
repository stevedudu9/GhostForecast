import hashlib
import logging
import os
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from fractions import Fraction
from math import ceil, isfinite
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from .comparison import ARTIFACT_DIR, DemoModelResults, ModelExecution, _measure_fit
from .data import HOUR, DemoDataset, Observation
from .evaluation import CONFIG, FINAL_ORIGINS, FoldResult, evaluate_model, model_run_id
from .models import MODEL_ADAPTERS, ModelId

LOGGER = logging.getLogger(__name__)
PROTOCOL_VERSION = 1
NOMINAL_LEVEL = Fraction(9, 10)
ALPHA = float(1 - NOMINAL_LEVEL)
NOMINAL_PERCENT = float(100 * NOMINAL_LEVEL)
CALIBRATION_ORIGINS = tuple(
    datetime(2024, 10, 25, tzinfo=timezone.utc) + index * CONFIG.step_hours * HOUR for index in range(30)
)
EXPECTED_RESIDUALS = len(CALIBRATION_ORIGINS) * CONFIG.horizon_hours
LAST_TARGET = CALIBRATION_ORIGINS[-1] + CONFIG.horizon_hours * HOUR
LAST_MATURITY = LAST_TARGET + CONFIG.availability_lag_hours * HOUR


class CalibrationError(ValueError):
    pass


@dataclass(frozen=True)
class LeadRadius:
    lead_hour: int
    residual_count: int
    rank: int
    radius_mw: float


@dataclass(frozen=True)
class CalibrationProfile:
    run_id: str
    protocol_version: int
    nominal_percent: float
    first_issue_at: datetime
    last_issue_at: datetime
    last_target_at: datetime
    last_maturity_at: datetime
    fold_count: int
    residual_count: int
    leads: tuple[LeadRadius, ...]


@dataclass(frozen=True)
class CalibrationResult:
    execution: ModelExecution
    profile: CalibrationProfile | None
    folds: tuple[FoldResult, ...] = ()


CALIBRATION_CODEC = TypeAdapter(CalibrationResult)


def calibration_run_id(dataset: DemoDataset, model: ModelId) -> str:
    fits = model_run_id(dataset, model, origins=CALIBRATION_ORIGINS)
    return hashlib.sha256(f"lead-absolute-residual:{PROTOCOL_VERSION}:{NOMINAL_LEVEL}:{fits}".encode()).hexdigest()


def conformal_radius(residuals: Sequence[float]) -> tuple[int, float]:
    count = len(residuals)
    rank = ceil((count + 1) * NOMINAL_LEVEL)
    if rank > count or any(not isfinite(error) or error < 0 for error in residuals):
        raise CalibrationError("A finite conformal radius requires enough valid absolute residuals.")
    return rank, sorted(residuals)[rank - 1]


def calibration_history(dataset: DemoDataset) -> tuple[Observation, ...]:
    if LAST_MATURITY > FINAL_ORIGINS[0] - CONFIG.availability_lag_hours * HOUR:
        raise CalibrationError("Calibration labels must mature before the first final information cutoff.")
    available = tuple(row for row in dataset.observations if row.timestamp <= LAST_TARGET)
    timestamps = {row.timestamp for row in available}
    if any(
        issue + lead * HOUR not in timestamps
        for issue in CALIBRATION_ORIGINS for lead in range(1, CONFIG.horizon_hours + 1)
    ):
        raise CalibrationError("One or more expected calibration targets are missing.")
    if any(current.timestamp != previous.timestamp + HOUR for previous, current in zip(available, available[1:])):
        raise CalibrationError("The hourly history preceding calibration targets is incomplete.")
    return available


def calibration_profile(identity: str, folds: Sequence[FoldResult]) -> CalibrationProfile:
    if tuple(fold.issue_at for fold in folds) != CALIBRATION_ORIGINS:
        raise CalibrationError("Calibration requires all 30 scheduled rolling origins.")

    residuals: list[list[float]] = [[] for _ in range(CONFIG.horizon_hours)]
    for fold in folds:
        if fold.train_end_at != fold.issue_at - CONFIG.availability_lag_hours * HOUR:
            raise CalibrationError("A calibration fold has an invalid information cutoff.")
        if len(fold.points) != CONFIG.horizon_hours:
            raise CalibrationError("Calibration requires all 24 leads in every fold.")
        for lead, point in enumerate(fold.points, 1):
            if point.lead_hour != lead or point.target_at != fold.issue_at + lead * HOUR:
                raise CalibrationError("A calibration forecast is misaligned.")
            residuals[lead - 1].append(abs(point.actual_mw - point.forecast_mw))

    leads = tuple(LeadRadius(lead, len(errors), *conformal_radius(errors)) for lead, errors in enumerate(residuals, 1))
    return CalibrationProfile(
        identity, PROTOCOL_VERSION, NOMINAL_PERCENT, CALIBRATION_ORIGINS[0], CALIBRATION_ORIGINS[-1],
        LAST_TARGET, LAST_MATURITY, len(folds), EXPECTED_RESIDUALS, leads,
    )


class CalibrationResults:
    def __init__(self, directory: Path | None = ARTIFACT_DIR) -> None:
        self.directory = directory
        self._results: dict[ModelId, tuple[str, CalibrationResult]] = {}

    def _artifact(self, identity: str) -> Path | None:
        if self.directory is None:
            return None
        path = self.directory / f"calibration-{identity}.json"
        if os.name == "nt":
            absolute = str(path.absolute())
            extended = "\\\\?\\"
            if len(absolute) >= 260 and not absolute.startswith(extended):
                # Win32's extended form supports deep checkout and temporary directories.
                if absolute.startswith("\\\\"):
                    return Path(extended + "UNC\\" + absolute[2:])
                return Path(extended + absolute)
        return path

    def cached(self, dataset: DemoDataset, model: ModelId) -> CalibrationResult | None:
        identity = calibration_run_id(dataset, model)
        path = self._artifact(identity)
        # Check the artifact when a different process prepares calibration during this API session.
        previous = self._results.get(model)
        if previous and previous[0] == identity and previous[1].profile:
            return previous[1]
        if path and path.is_file():
            try:
                saved = CALIBRATION_CODEC.validate_json(path.read_bytes())
                if (
                    saved.profile is not None and saved.execution.model_id == model
                    and saved.execution.dataset_sha256 == dataset.metadata.sha256
                    and saved.execution.status == "ready" and saved.execution.score_count == EXPECTED_RESIDUALS
                    and saved.profile == calibration_profile(identity, saved.folds)
                ):
                    self._results[model] = (identity, saved)
                    return saved
            except (OSError, ValidationError, CalibrationError):
                LOGGER.warning("Unable to verify the saved calibration for %s.", model)
            return CalibrationResult(self._unavailable(dataset, model, "The saved calibration could not be verified."), None)
        return previous[1] if previous and previous[0] == identity else None

    @staticmethod
    def _unavailable(dataset: DemoDataset, model: ModelId, reason: str) -> ModelExecution:
        return ModelExecution(
            model, MODEL_ADAPTERS[model].label, dataset.metadata.sha256, "unavailable", 0, 0,
            EXPECTED_RESIDUALS, None, (), reason,
        )

    def prepare(self, dataset: DemoDataset, model: ModelId) -> CalibrationResult:
        saved = self.cached(dataset, model)
        if saved and saved.profile:
            return saved
        identity = calibration_run_id(dataset, model)
        try:
            observations = calibration_history(dataset)
        except CalibrationError as error:
            result = CalibrationResult(self._unavailable(dataset, model, str(error)), None)
        else:
            execution, folds = _measure_fit(
                dataset, model, lambda: evaluate_model(observations, MODEL_ADAPTERS[model], CALIBRATION_ORIGINS),
                expected_scores=EXPECTED_RESIDUALS,
            )
            if folds is None:
                result = CalibrationResult(execution, None)
            else:
                try:
                    result = CalibrationResult(execution, calibration_profile(identity, folds), folds)
                except CalibrationError as error:
                    result = CalibrationResult(replace(execution, status="unavailable", failure_reason=str(error)), None)
        self._results[model] = (identity, result)
        path = self._artifact(identity)
        if result.profile and path:
            DemoModelResults._write_artifact(path, CALIBRATION_CODEC.dump_json(result), model)
        return result
