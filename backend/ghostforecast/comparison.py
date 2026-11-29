import logging
import warnings
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from time import perf_counter
from typing import Literal

from pydantic import TypeAdapter, ValidationError
from threadpoolctl import threadpool_limits

from .data import DemoDataset
from .diagnostics import ShockDiagnostics, SignedErrors, clean_signed_errors, shock_diagnostics
from .evaluation import CONFIG, FINAL_ORIGINS, BaselineRun, ModelFitError, model_run_id, run_demo_model
from .models import MODEL_ADAPTERS, ModelId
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


MODEL_RESULT_CODEC = TypeAdapter(EvaluatedModel)


def _fit_model(dataset: DemoDataset, model_id: ModelId) -> EvaluatedModel:
    messages: tuple[str, ...] = ()
    failure = None
    run = None
    start = perf_counter()
    try:
        if model_id == ModelId.SEASONAL_NAIVE:
            run = run_demo_model(dataset, model_id)
        else:
            # BLAS thread limits and warning filters are process-wide settings.
            with CHALLENGER_FIT_LOCK, threadpool_limits(limits=1, user_api="blas"):
                start = perf_counter()
                with warnings.catch_warnings(record=True) as recorded:
                    warnings.simplefilter("always", UserWarning)
                    run = run_demo_model(dataset, model_id)
                messages = tuple(dict.fromkeys(str(item.message) for item in recorded))
    except ModelFitError as error:
        LOGGER.exception("%s failed at the %s UTC origin", model_id, error.issue_at)
        failure = error

    count = run.summary.score_count if run else failure.completed_score_count if failure else 0
    return EvaluatedModel(
        execution=ModelExecution(
            model_id, MODEL_ADAPTERS[model_id].label, dataset.metadata.sha256,
            "ready" if run else "unavailable", (perf_counter() - start) * 1000,
            count, EXPECTED_SCORES, failure.issue_at if failure else None, messages,
        ),
        run=run,
        signed_errors=clean_signed_errors(run) if run else None,
    )


class DemoModelResults:
    def __init__(self, directory: Path | None = ARTIFACT_DIR) -> None:
        self.directory = directory
        self._locks = {model_id: Lock() for model_id in ModelId}
        self._latest: dict[ModelId, EvaluatedModel] = {}

    def evaluate(self, dataset: DemoDataset, model_id: ModelId) -> EvaluatedModel:
        identity = model_run_id(dataset, model_id)
        with self._locks[model_id]:
            previous = self._latest.get(model_id)
            if previous and previous.run and previous.run.run_id == identity:
                return previous

            artifact = self.directory / f"{identity}.json" if self.directory else None
            if artifact and artifact.is_file():
                try:
                    saved = MODEL_RESULT_CODEC.validate_json(artifact.read_bytes())
                    if (
                        saved.run and saved.run.run_id == identity and saved.run.dataset == dataset.metadata
                        and saved.execution.model_id == model_id and saved.execution.status == "ready"
                        and saved.execution.score_count == EXPECTED_SCORES
                        and saved.run.summary.score_count == EXPECTED_SCORES
                        and len(saved.run.folds) == len(FINAL_ORIGINS)
                    ):
                        if saved.signed_errors is None:
                            saved = replace(saved, signed_errors=clean_signed_errors(saved.run))
                        self._latest[model_id] = saved
                        return saved
                except (OSError, ValidationError):
                    LOGGER.warning("Unable to read the generated result for %s. Recomputing it.", model_id)

            result = _fit_model(dataset, model_id)
            if result.run:
                self._latest[model_id] = result
                if artifact:
                    self._write_artifact(artifact, result)
            return result

    @staticmethod
    def _write_artifact(path: Path, result: EvaluatedModel) -> None:
        temporary_path = None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as temporary:
                temporary_path = Path(temporary.name)
                temporary.write(MODEL_RESULT_CODEC.dump_json(result))
            temporary_path.replace(path)
        except OSError:
            LOGGER.warning("Unable to persist the computed result for %s", result.execution.model_id)
        finally:
            if temporary_path:
                try:
                    temporary_path.unlink(missing_ok=True)
                except OSError:
                    LOGGER.warning("Unable to remove a temporary model result")

    def shock(self, dataset: DemoDataset, model_id: ModelId, severity: OutcomeShockSeverity) -> EvaluatedShock:
        result = self.evaluate(dataset, model_id)
        if result.run is None:
            return EvaluatedShock(result.execution, None, None)
        start = perf_counter()
        outcome = run_outcome_shock(result.run, severity)
        diagnostics = shock_diagnostics(outcome)
        return EvaluatedShock(result.execution, (perf_counter() - start) * 1000, outcome, diagnostics)
