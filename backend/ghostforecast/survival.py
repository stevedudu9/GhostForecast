from dataclasses import dataclass, field
from datetime import datetime
from math import fsum
from typing import Literal

from .calibration import NOMINAL_PERCENT, CalibrationResults
from .comparison import EXPECTED_SCORES, DemoModelResults, EvaluatedModel, ModelExecution, score_shock
from .data import DatasetMetadata, DemoDataset
from .evaluation import CONFIG, FINAL_ORIGINS, BaselineRun
from .intervals import IntervalEvaluation, evaluate_intervals
from .models import MODEL_ADAPTERS, ModelId
from .outages import HistoricalOutageRun, InputOutagePreset
from .scenarios import MAE_TOLERANCE_MULTIPLIER, OutcomeShockRun, OutcomeShockSeverity

Metric = Literal["mae", "degradation", "signed_error"]
EvidenceRun = BaselineRun | OutcomeShockRun | HistoricalOutageRun


@dataclass(frozen=True)
class MatrixScenario:
    id: str
    label: str
    family: Literal["clean", "outcome_shock", "historical_outage"]
    is_control: bool
    severity: OutcomeShockSeverity | None = None
    preset: InputOutagePreset | None = None


OUTAGE_LABELS = {
    InputOutagePreset.NONE: "0 h control",
    InputOutagePreset.RECENT_6H: "Recent 6 h",
    InputOutagePreset.RECENT_24H: "Recent 24 h",
    InputOutagePreset.WEEKLY_REFERENCE_24H: "Weekly reference",
}
SCENARIOS = (
    MatrixScenario("clean", "Clean", "clean", True),
    *(MatrixScenario(
        f"outcome_{severity.value}", f"+{severity.value}%" if severity else "0% control", "outcome_shock",
        severity == OutcomeShockSeverity.ZERO, severity=severity,
    ) for severity in OutcomeShockSeverity),
    *(MatrixScenario(
        f"outage_{preset.value}", OUTAGE_LABELS[preset], "historical_outage",
        preset == InputOutagePreset.NONE, preset=preset,
    ) for preset in InputOutagePreset),
)
SCENARIO_BY_ID = {scenario.id: scenario for scenario in SCENARIOS}
METRICS: tuple[Metric, ...] = ("mae", "degradation", "signed_error")


@dataclass(frozen=True)
class MatrixScores:
    clean_mae_mw: float
    mae_mw: float
    mae_change_mw: float
    degradation_percent: float | None
    signed_error_mw: float
    within_tolerance: bool | None


@dataclass(frozen=True)
class MatrixCell:
    scenario_id: str
    status: Literal["ready", "not_run", "unavailable"]
    scores: MatrixScores | None = None
    run_id: str | None = None
    score_count: int = 0
    evaluation_ms: float | None = None
    scoring_ms: float | None = None
    failed_issue_at: datetime | None = None
    reason: str | None = None
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class RobustnessSummary:
    expected_count: int
    ready_count: int
    exceeds_count: int
    mean_mae_mw: float | None
    worst_mae_mw: float | None
    mean_degradation_percent: float | None
    worst_degradation_percent: float | None
    outage_evaluation_ms: float | None


@dataclass(frozen=True)
class MatrixRow:
    model_id: ModelId
    label: str
    cells: tuple[MatrixCell, ...]
    robustness: RobustnessSummary


@dataclass(frozen=True)
class SurvivalMatrix:
    dataset: DatasetMetadata
    fold_count: int
    horizon_hours: int
    availability_lag_hours: int
    expected_score_count: int
    mae_tolerance_multiplier: float
    scenarios: tuple[MatrixScenario, ...]
    rows: tuple[MatrixRow, ...]
    leaders: dict[str, dict[Metric, tuple[ModelId, ...]]]
    nominal_interval_percent: float = NOMINAL_PERCENT
    uncertainty: dict[ModelId, dict[str, IntervalEvaluation]] = field(default_factory=dict)


@dataclass(frozen=True)
class CellEvidence:
    cell: MatrixCell
    scenario: MatrixScenario
    run: EvidenceRun | None
    peer_mae_mw: float | None
    peer_fold_mae_mw: tuple[float, ...]


def summarize_robustness(cells: tuple[MatrixCell, ...]) -> RobustnessSummary:
    by_id = {cell.scenario_id: cell for cell in cells}
    scenarios = tuple(scenario for scenario in SCENARIOS if not scenario.is_control)
    ready_cells = [by_id[scenario.id] for scenario in scenarios if scenario.id in by_id]
    scores = [cell.scores for cell in ready_cells if cell.status == "ready" and cell.scores is not None]
    relative = [score.degradation_percent for score in scores if score.degradation_percent is not None]
    complete = len(scores) == len(scenarios)
    refits = [
        by_id[scenario.id].evaluation_ms
        for scenario in scenarios if scenario.family == "historical_outage" and scenario.id in by_id
        and by_id[scenario.id].status == "ready"
    ]
    return RobustnessSummary(
        expected_count=len(scenarios),
        ready_count=len(scores),
        exceeds_count=sum(score.within_tolerance is False for score in scores),
        mean_mae_mw=fsum(score.mae_mw for score in scores) / len(scores) if complete else None,
        worst_mae_mw=max(score.mae_mw for score in scores) if complete else None,
        mean_degradation_percent=fsum(relative) / len(relative) if len(relative) == len(scenarios) else None,
        worst_degradation_percent=max(relative) if len(relative) == len(scenarios) else None,
        outage_evaluation_ms=fsum(runtime for runtime in refits if runtime is not None)
        if len(refits) == sum(scenario.family == "historical_outage" for scenario in scenarios)
        and all(runtime is not None for runtime in refits) else None,
    )


def metric_leaders(rows: tuple[MatrixRow, ...], index: int) -> dict[Metric, tuple[ModelId, ...]]:
    values: dict[Metric, dict[ModelId, float]] = {metric: {} for metric in METRICS}
    for row in rows:
        scores = row.cells[index].scores
        if row.cells[index].status != "ready" or scores is None:
            continue
        values["mae"][row.model_id] = scores.mae_mw
        values["signed_error"][row.model_id] = abs(scores.signed_error_mw)
        if scores.degradation_percent is not None:
            values["degradation"][row.model_id] = scores.degradation_percent
    return {
        metric: tuple(model for model, value in candidates.items() if value == min(candidates.values()))
        for metric, candidates in values.items()
    }


def _unavailable(scenario: MatrixScenario, execution: ModelExecution | None, reason: str) -> MatrixCell:
    if execution is None:
        return MatrixCell(scenario.id, "not_run", reason=reason)
    return MatrixCell(
        scenario.id, "unavailable", score_count=execution.score_count,
        evaluation_ms=execution.evaluation_ms if execution.failed_issue_at else None,
        failed_issue_at=execution.failed_issue_at, reason=execution.failure_reason or reason, warnings=execution.warnings,
    )


def _resolve(
    dataset: DemoDataset, store: DemoModelResults, model: ModelId, scenario: MatrixScenario,
    clean: EvaluatedModel | None,
) -> tuple[MatrixCell, EvidenceRun | None]:
    if clean is None or clean.run is None:
        execution = clean.execution if clean else None
        return _unavailable(scenario, execution, "Run the clean benchmark to prepare this result."), None

    baseline = clean.run
    clean_mae = baseline.summary.mae_mw
    if scenario.family == "clean":
        assert clean.signed_errors is not None
        scores = MatrixScores(clean_mae, clean_mae, 0, None, clean.signed_errors.mean_forecast_error_mw, None)
        return MatrixCell(
            scenario.id, "ready", scores, baseline.run_id, baseline.summary.score_count,
            clean.execution.evaluation_ms, warnings=clean.execution.warnings,
        ), baseline

    if scenario.severity is not None:
        result = score_shock(clean, scenario.severity)
        run = result.outcome
        assert run is not None and result.diagnostics is not None
        signed_error = result.diagnostics.stressed.mean_forecast_error_mw
        evaluation_ms = 0.0
    else:
        assert scenario.preset is not None
        result = store.cached_outage(dataset, model, baseline, scenario.preset)
        if result is None or result.outcome is None:
            execution = result.execution if result else None
            return _unavailable(scenario, execution, "Run this historical outage to prepare its results."), None
        run = result.outcome
        signed_error = run.corrupted_signed_errors.mean_forecast_error_mw
        evaluation_ms = result.execution.evaluation_ms

    summary = run.summary
    scores = MatrixScores(
        summary.clean_mae_mw, summary.stressed_mae_mw, summary.mae_change_mw, summary.degradation_percent,
        signed_error, run.within_tolerance,
    )
    return MatrixCell(
        scenario.id, "ready", scores, run.run_id, summary.score_count, evaluation_ms,
        result.scoring_ms, warnings=result.execution.warnings,
    ), run


def build_survival_matrix(
    dataset: DemoDataset, store: DemoModelResults, calibrations: CalibrationResults | None = None,
) -> SurvivalMatrix:
    rows = []
    uncertainty = {}
    for model, adapter in MODEL_ADAPTERS.items():
        clean = store.cached_model(dataset, model)
        resolved = tuple(_resolve(dataset, store, model, scenario, clean) for scenario in SCENARIOS)
        cells = tuple(cell for cell, _ in resolved)
        if calibrations is not None:
            profile = calibrations.cached(dataset, model)
            uncertainty[model] = {
                cell.scenario_id: evaluate_intervals(
                    run, profile, point_status=cell.status, point_reason=cell.reason, include_folds=False,
                )
                for cell, run in resolved
            }
        rows.append(MatrixRow(model, adapter.label, cells, summarize_robustness(cells)))
    model_rows = tuple(rows)
    return SurvivalMatrix(
        dataset.metadata, len(FINAL_ORIGINS), CONFIG.horizon_hours, CONFIG.availability_lag_hours,
        EXPECTED_SCORES, MAE_TOLERANCE_MULTIPLIER, SCENARIOS, model_rows,
        {scenario.id: metric_leaders(model_rows, index) for index, scenario in enumerate(SCENARIOS)},
        uncertainty=uncertainty,
    )


def survival_intervals(
    dataset: DemoDataset, store: DemoModelResults, calibrations: CalibrationResults, model: ModelId, scenario: MatrixScenario,
) -> IntervalEvaluation:
    cell, run = _resolve(dataset, store, model, scenario, store.cached_model(dataset, model))
    return evaluate_intervals(
        run, calibrations.cached(dataset, model), point_status=cell.status, point_reason=cell.reason,
    )


def _fold_keys(run: EvidenceRun) -> tuple:
    return tuple(
        (fold.issue_at, fold.train_end_at, tuple((point.target_at, point.actual_mw) for point in fold.points))
        for fold in run.folds
    )


def survival_evidence(
    dataset: DemoDataset, store: DemoModelResults, model: ModelId, scenario: MatrixScenario,
) -> CellEvidence:
    cell, run = _resolve(dataset, store, model, scenario, store.cached_model(dataset, model))
    if run is None:
        return CellEvidence(cell, scenario, None, None, ())
    if model == ModelId.SEASONAL_NAIVE:
        peer, peer_run = cell, run
    else:
        reference = ModelId.SEASONAL_NAIVE
        peer, peer_run = _resolve(dataset, store, reference, scenario, store.cached_model(dataset, reference))
    if peer_run is None or peer.scores is None or _fold_keys(run) != _fold_keys(peer_run):
        return CellEvidence(cell, scenario, run, None, ())
    fold_maes = (
        tuple(fold.mae_mw for fold in peer_run.folds) if isinstance(peer_run, BaselineRun)
        else tuple(fold.comparison.stressed_mae_mw for fold in peer_run.folds)
    )
    return CellEvidence(cell, scenario, run, peer.scores.mae_mw, fold_maes)
