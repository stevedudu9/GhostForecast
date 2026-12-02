import logging
import warnings
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from time import perf_counter
from typing import Literal, TypeVar

from pydantic import TypeAdapter, ValidationError
from threadpoolctl import threadpool_limits

from .chronos_model import ChronosError
from .data import DemoDataset
from .diagnostics import ShockDiagnostics, SignedErrors, clean_signed_errors, shock_diagnostics
from .evaluation import (
    CONFIG, FINAL_ORIGINS, BaselineRun, InsufficientHistoryError, ModelFitError, model_run_id, run_demo_model,
)
from .models import MODEL_ADAPTERS, ModelId
from .outages import (
    OUTAGE_CONFIGS, HistoricalOutageRun, InputOutagePreset, InsufficientOutageHistory,
    evaluate_outage_forecasts, historical_outage_run_id, score_historical_outage,
)
from .scenarios import OutcomeShockRun, OutcomeShockSeverity, run_outcome_shock

LOGGER = logging.getLogger(__name__)
ARTIFACT_DIR = Path(__file__).resolve().parents[2] / "artifacts" / "model-runs-v1"
EXPECTED_SCORES = len(FINAL_ORIGINS) * CONFIG.horizon_hours
CHALLENGER_FIT_LOCK = Lock()


@dataclass(frozen=True)
class ModelExecution:
    model_id: ModelId
    label: str
    dataset_sha256: str
    status: Literal["ready", "unavailable"]
    evaluation_ms: float
    score_count: int
    expected_score_count: int
    failed_issue_at: datetime | None
    warnings: tuple[str, ...]
    failure_reason: str | None = None


@dataclass(frozen=True)
class EvaluatedModel:
    execution: ModelExecution
    run: BaselineRun | None
    signed_errors: SignedErrors | None = None


@dataclass(frozen=True)
class EvaluatedShock:
    execution: ModelExecution
    scoring_ms: float | None
    outcome: OutcomeShockRun | None
    diagnostics: ShockDiagnostics | None = None


@dataclass(frozen=True)
class EvaluatedOutage:
    execution: ModelExecution
    scoring_ms: float | None
    outcome: HistoricalOutageRun | None


MODEL_RESULT_CODEC = TypeAdapter(EvaluatedModel)
OUTAGE_RESULT_CODEC = TypeAdapter(EvaluatedOutage)
FitResult = TypeVar("FitResult")


def _measure_fit(
    dataset: DemoDataset, model_id: ModelId, fit: Callable[[], FitResult], *,
    expected_scores: int = EXPECTED_SCORES,
) -> tuple[ModelExecution, FitResult | None]:
    messages: tuple[str, ...] = ()
    failure = None
    run = None
    start = perf_counter()
    try:
        if model_id == ModelId.SEASONAL_NAIVE:
            run = fit()
        else:
            # BLAS thread limits and warning filters are process-wide settings.
            with CHALLENGER_FIT_LOCK, threadpool_limits(limits=1, user_api="blas"):
                start = perf_counter()
                with warnings.catch_warnings(record=True) as recorded:
                    warnings.simplefilter("always", UserWarning)
                    try:
                        run = fit()
                    finally:
                        messages = tuple(dict.fromkeys(str(item.message) for item in recorded))
    except (ModelFitError, InsufficientHistoryError) as error:
        LOGGER.exception("%s evaluation failed at the %s UTC origin", model_id, error.issue_at)
        failure = error

    failure_reason = None
    if isinstance(failure, InsufficientHistoryError):
        failure_reason = "Available history is incomplete or below the minimum training length."
    elif failure:
        cause = failure.__cause__
        failure_reason = str(cause) if isinstance(cause, (InsufficientOutageHistory, ChronosError)) else "The forecast fit failed."
    execution = ModelExecution(
        model_id, MODEL_ADAPTERS[model_id].label, dataset.metadata.sha256,
        "ready" if run is not None else "unavailable", (perf_counter() - start) * 1000,
        failure.completed_score_count if failure else expected_scores, expected_scores,
        failure.issue_at if failure else None, messages, failure_reason,
    )
    return execution, run


def _fit_model(dataset: DemoDataset, model_id: ModelId) -> EvaluatedModel:
    execution, run = _measure_fit(dataset, model_id, lambda: run_demo_model(dataset, model_id))
    if run:
        execution = replace(execution, score_count=run.summary.score_count)
    return EvaluatedModel(execution, run, clean_signed_errors(run) if run else None)


def score_shock(result: EvaluatedModel, severity: OutcomeShockSeverity) -> EvaluatedShock:
    if result.run is None:
        return EvaluatedShock(result.execution, None, None)
    start = perf_counter()
    outcome = run_outcome_shock(result.run, severity)
    diagnostics = shock_diagnostics(outcome)
    return EvaluatedShock(result.execution, (perf_counter() - start) * 1000, outcome, diagnostics)


class DemoModelResults:
    def __init__(self, directory: Path | None = ARTIFACT_DIR) -> None:
        self.directory = directory
        self._locks = {model_id: Lock() for model_id in ModelId}
        self._latest: dict[ModelId, EvaluatedModel] = {}
        self._failed: dict[ModelId, tuple[str, EvaluatedModel]] = {}
        self._outage_locks = {(model, preset): Lock() for model in ModelId for preset in InputOutagePreset}
        self._outages: dict[tuple[ModelId, InputOutagePreset], EvaluatedOutage] = {}
        self._failed_outages: dict[tuple[ModelId, InputOutagePreset], tuple[str, EvaluatedOutage]] = {}

    def cached_model(self, dataset: DemoDataset, model_id: ModelId) -> EvaluatedModel | None:
        """Inspect in-memory or persisted results without waiting for an active fit."""
        identity = model_run_id(dataset, model_id)
        previous = self._latest.get(model_id)
        if previous and previous.run and previous.run.run_id == identity:
            return previous

        failure = self._failed.get(model_id)
        artifact = self.directory / f"{identity}.json" if self.directory else None
        if artifact and artifact.is_file():
            try:
                saved = MODEL_RESULT_CODEC.validate_json(artifact.read_bytes())
                if (
                    saved.run and saved.run.run_id == identity and saved.run.dataset == dataset.metadata
                    and saved.execution.model_id == model_id and saved.execution.status == "ready"
                    and saved.execution.dataset_sha256 == dataset.metadata.sha256
                    and saved.execution.score_count == EXPECTED_SCORES
                    and saved.run.summary.score_count == EXPECTED_SCORES
                    and len(saved.run.folds) == len(FINAL_ORIGINS)
                ):
                    if saved.signed_errors is None:
                        saved = replace(saved, signed_errors=clean_signed_errors(saved.run))
                    return saved
            except (OSError, ValidationError):
                LOGGER.warning("Unable to read the generated result for %s.", model_id)
            return failure[1] if failure and failure[0] == identity else EvaluatedModel(
                self._invalid_artifact(dataset, model_id), None,
            )
        return failure[1] if failure and failure[0] == identity else None

    def evaluate(self, dataset: DemoDataset, model_id: ModelId) -> EvaluatedModel:
        with self._locks[model_id]:
            saved = self.cached_model(dataset, model_id)
            if saved and saved.run:
                self._latest[model_id] = saved
                return saved

            identity = model_run_id(dataset, model_id)
            result = _fit_model(dataset, model_id)
            if result.run:
                self._latest[model_id] = result
                self._failed.pop(model_id, None)
                if self.directory:
                    artifact = self.directory / f"{identity}.json"
                    self._write_artifact(artifact, MODEL_RESULT_CODEC.dump_json(result), model_id)
            else:
                self._failed[model_id] = (identity, result)
            return result

    @staticmethod
    def _invalid_artifact(dataset: DemoDataset, model_id: ModelId) -> ModelExecution:
        return ModelExecution(
            model_id, MODEL_ADAPTERS[model_id].label, dataset.metadata.sha256,
            "unavailable", 0, 0, EXPECTED_SCORES, None, (),
            "The saved result could not be verified. Rerun this benchmark.",
        )

    @staticmethod
    def _write_artifact(path: Path, payload: bytes, model_id: ModelId) -> None:
        temporary_path = None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as temporary:
                temporary_path = Path(temporary.name)
                temporary.write(payload)
            temporary_path.replace(path)
        except OSError:
            LOGGER.warning("Unable to persist the computed result for %s", model_id)
        finally:
            if temporary_path:
                try:
                    temporary_path.unlink(missing_ok=True)
                except OSError:
                    LOGGER.warning("Unable to remove a temporary model result")

    def shock(self, dataset: DemoDataset, model_id: ModelId, severity: OutcomeShockSeverity) -> EvaluatedShock:
        return score_shock(self.evaluate(dataset, model_id), severity)

    def cached_outage(
        self, dataset: DemoDataset, model_id: ModelId, baseline: BaselineRun, preset: InputOutagePreset,
    ) -> EvaluatedOutage | None:
        config = OUTAGE_CONFIGS[preset]
        identity = historical_outage_run_id(baseline.run_id, config)
        key = (model_id, preset)
        previous = self._outages.get(key)
        if previous and previous.outcome and previous.outcome.run_id == identity:
            return previous

        failure = self._failed_outages.get(key)
        artifact = self.directory / f"outage-{identity}.json" if self.directory else None
        if artifact and artifact.is_file():
            try:
                saved = OUTAGE_RESULT_CODEC.validate_json(artifact.read_bytes())
                if (
                    saved.outcome and saved.outcome.run_id == identity
                    and saved.outcome.baseline_run_id == baseline.run_id and saved.outcome.config == config
                    and saved.execution.model_id == model_id and saved.execution.status == "ready"
                    and saved.execution.dataset_sha256 == dataset.metadata.sha256
                    and saved.execution.score_count == EXPECTED_SCORES
                    and saved.outcome.summary.score_count == EXPECTED_SCORES
                    and len(saved.outcome.folds) == len(FINAL_ORIGINS)
                ):
                    return saved
            except (OSError, ValidationError):
                LOGGER.warning("Unable to read the generated outage result for %s.", model_id)
            return failure[1] if failure and failure[0] == identity else EvaluatedOutage(
                self._invalid_artifact(dataset, model_id), None, None,
            )
        return failure[1] if failure and failure[0] == identity else None

    def historical_outage(
        self, dataset: DemoDataset, model_id: ModelId, preset: InputOutagePreset,
    ) -> EvaluatedOutage:
        clean = self.evaluate(dataset, model_id)
        baseline = clean.run
        if baseline is None:
            execution = replace(clean.execution, failure_reason="Clean benchmark unavailable. " + (
                clean.execution.failure_reason or "The forecast fit failed."
            ))
            return EvaluatedOutage(execution, None, None)

        config = OUTAGE_CONFIGS[preset]
        identity = historical_outage_run_id(baseline.run_id, config)
        key = (model_id, preset)
        with self._outage_locks[key]:
            saved = self.cached_outage(dataset, model_id, baseline, preset)
            if saved and saved.outcome:
                self._outages[key] = saved
                return saved

            if preset == InputOutagePreset.NONE:
                execution = replace(clean.execution, evaluation_ms=0, warnings=())
                evaluated = (baseline.folds, {})
            else:
                execution, evaluated = _measure_fit(dataset, model_id, lambda: evaluate_outage_forecasts(
                    dataset, MODEL_ADAPTERS[model_id], baseline, config,
                ))
            if evaluated is None:
                failed = EvaluatedOutage(execution, None, None)
                self._failed_outages[key] = (identity, failed)
                return failed

            start = perf_counter()
            forecasts, evidence = evaluated
            outcome = score_historical_outage(baseline, config, forecasts, evidence)
            result = EvaluatedOutage(execution, (perf_counter() - start) * 1000, outcome)
            self._outages[key] = result
            self._failed_outages.pop(key, None)
            if self.directory:
                artifact = self.directory / f"outage-{identity}.json"
                self._write_artifact(artifact, OUTAGE_RESULT_CODEC.dump_json(result), model_id)
            return result
