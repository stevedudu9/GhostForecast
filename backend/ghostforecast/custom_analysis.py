"""Bounded rolling fits and evidence for a single validated custom upload."""

import hashlib
import json
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from importlib.metadata import version
from math import fsum, isfinite
from time import perf_counter

from .custom_input import CustomConfig, InputError, Series, parse_series, schedule
from .investigator import ASSUMPTIONS, Investigation, investigate
from .scenario_compiler import OUTCOME_KINDS, scenario_id
from .scenario_results import exploration_report, scored_cell, unavailable
from .statistical import (
    MAE_TOLERANCE_MULTIPLIER, NOMINAL_PERCENT, forward_fill_window, increased_target, interval_components,
    residual_quantile,
)


PROTOCOL = "custom-hourly-v1"
MODELS = {"seasonal_naive": "Seasonal Naive", "lightgbm": "LightGBM"}
CUSTOM_ROUNDS = 40
PSEUDO_STEP = 6


@dataclass(frozen=True)
class Scenario:
    id: str
    label: str
    family: str
    is_control: bool = False
    severity: int = 0


SCENARIOS = (
    Scenario("clean", "Clean", "clean", True),
    Scenario("outcome_10", "+10% · leads 7–12", "outcome_shock", severity=10),
    Scenario("outcome_25", "+25% · leads 7–12", "outcome_shock", severity=25),
    Scenario("outage_recent_6h", "Recent 6 hours", "historical_outage"),
    Scenario("outage_seasonal", "Seasonal reference", "historical_outage"),
)


@dataclass(frozen=True)
class FitResult:
    folds: tuple | None
    elapsed_ms: float
    completed: int
    failed_issue_at: str | None = None


def seasonal_forecast(history: Sequence[float], season: int, steps: int) -> tuple[float, ...]:
    if len(history) < season:
        raise ValueError("No complete seasonal cycle at this cutoff.")
    return tuple(history[len(history) - season + index % season] for index in range(steps))


def lightgbm_forecast(history: Sequence[float], steps: int, cutoff: datetime) -> Sequence[float]:
    import numpy as np

    from .lightgbm_model import HISTORY_HOURS, fit_direct_forecast

    first_hour = int(cutoff.timestamp()) // 3600 - len(history) + 1
    observed = np.asarray(history, dtype=float)
    cutoffs = np.arange(HISTORY_HOURS - 1, len(history) - 1)
    cutoffs = cutoffs[(first_hour + cutoffs) % PSEUDO_STEP == PSEUDO_STEP - 1]
    row_cutoffs = np.repeat(cutoffs, steps)
    row_steps = np.tile(np.arange(1, steps + 1), len(cutoffs))
    available = row_cutoffs + row_steps < len(observed)
    return fit_direct_forecast(observed, first_hour, steps, row_cutoffs[available], row_steps[available], CUSTOM_ROUNDS)


def fold_forecast(series: Series, config: CustomConfig, model: str, issue: int,
                  outage: str | tuple[int, int] | None = None) -> tuple[float, ...]:
    # Index issue is excluded from training. The first model step reaches issue and is discarded.
    history = series.values[:issue]
    if outage == "outage_recent_6h":
        history = forward_fill_window(history, issue - 6, issue)
    elif outage == "outage_seasonal":
        start = issue - config.season + 1
        history = forward_fill_window(history, start, start + config.horizon)
    elif isinstance(outage, tuple):
        newest, duration = outage
        stop = issue - newest
        history = forward_fill_window(history, stop - duration, stop)
    steps = config.horizon + 1
    raw = (seasonal_forecast(history, config.season, steps) if model == "seasonal_naive"
           else lightgbm_forecast(history, steps, series.timestamps[issue - 1]))
    forecast = tuple(float(value) for value in raw[1:])
    if len(forecast) != config.horizon or any(not isfinite(value) for value in forecast):
        raise ValueError("The model returned a non-finite or incomplete forecast.")
    return forecast


def fit_origins(
    series: Series, config: CustomConfig, model: str, origins: Sequence[int],
    progress: Callable[[], None], outage: str | tuple[int, int] | None = None,
) -> FitResult:
    started = perf_counter()
    folds = []
    for issue in origins:
        try:
            folds.append(fold_forecast(series, config, model, issue, outage))
        except Exception:
            return FitResult(None, (perf_counter() - started) * 1000, len(folds), series.timestamps[issue].isoformat())
        progress()
    return FitResult(tuple(folds), (perf_counter() - started) * 1000, len(folds))


def calibration_quantiles(series: Series, origins: Sequence[int], fit: FitResult, horizon: int) -> list[tuple[int, float]] | None:
    if fit.folds is None:
        return None
    return [residual_quantile([abs(forecasts[lead - 1] - series.values[issue + lead])
                              for issue, forecasts in zip(origins, fit.folds, strict=True)])
            for lead in range(1, horizon + 1)]


def _unavailable(model: str, scenario: Scenario, reason: str, fit: FitResult | None, horizon: int) -> dict:
    return {"model": model, "scenario": scenario.id, "status": "unavailable", "reason": reason,
            "score_count": fit.completed * horizon if fit else 0,
            "failed_issue_at": fit.failed_issue_at if fit else None,
            "evaluation_ms": fit.elapsed_ms if fit else None}


def _score(
    series: Series, origins: tuple[int, ...], config: CustomConfig, model: str, scenario: Scenario,
    clean_mae: float | None, fit: FitResult, radii: list[float] | None, run_id: str,
) -> dict:
    folds, errors, widths, winklers = [], [], [], []
    covered_count = 0
    for issue, forecast in zip(origins, fit.folds, strict=True):
        points, fold_errors = [], []
        for lead, prediction in enumerate(forecast, 1):
            observed = series.values[issue + lead]
            shocked = bool(scenario.severity and 7 <= lead <= 12)
            target = increased_target(observed, scenario.severity) if shocked else observed
            fold_errors.append(prediction - target)
            lower = upper = covered = None
            if radii is not None:
                lower, upper, covered, width, winkler = interval_components(prediction, radii[lead - 1], target)
                covered_count += covered
                widths.append(width)
                winklers.append(winkler)
            points.append({"lead": lead, "target_at": series.timestamps[issue + lead].isoformat(), "observed": observed,
                           "scoring_target": target, "forecast": prediction, "lower": lower, "upper": upper, "covered": covered})
        errors.extend(fold_errors)
        folds.append({"issue_at": series.timestamps[issue].isoformat(), "cutoff_at": series.timestamps[issue - 1].isoformat(),
                      "mae": fsum(map(abs, fold_errors)) / len(fold_errors), "points": points})
    count = len(errors)
    mae = fsum(map(abs, errors)) / count
    change = 100 * (mae - clean_mae) / clean_mae if clean_mae else None
    coverage = 100 * covered_count / count if radii is not None else None
    return {
        "run_id": run_id, "model": model, "scenario": scenario.id, "status": "ready", "mae": mae,
        "clean_mae": mae if clean_mae is None else clean_mae, "signed_error": fsum(errors) / count,
        "degradation_percent": change if change is not None and isfinite(change) else None,
        "within_tolerance": mae <= MAE_TOLERANCE_MULTIPLIER * clean_mae if clean_mae is not None else None,
        "score_count": count, "evaluation_ms": 0 if scenario.severity else fit.elapsed_ms,
        "interval": {"coverage_percent": coverage, "covered_count": covered_count, "score_count": count,
                     "coverage_deficit_pp": max(0, NOMINAL_PERCENT - coverage), "mean_width": fsum(widths) / count,
                     "mean_winkler": fsum(winklers) / count} if coverage is not None else None,
        "folds": folds,
    }


def _audit(series: Series, config: CustomConfig, cells: Sequence[dict], profiles: dict) -> dict:
    """Adapt unit-neutral local evidence to the existing Investigator's internal matrix schema."""
    uncertainty = {model: {} for model in MODELS}
    runs = {}
    rows = [{"model_id": model, "label": label, "cells": []} for model, label in MODELS.items()]
    for cell in cells:
        model, scenario = cell["model"], cell["scenario"]
        row = next(row for row in rows if row["model_id"] == model)
        summarized = {"scenario_id": scenario, "status": cell["status"], "score_count": cell["score_count"]}
        row["cells"].append(summarized)
        if cell["status"] != "ready":
            continue
        summarized.update(run_id=cell["run_id"], evaluation_ms=cell["evaluation_ms"], scores={
            "mae_mw": cell["mae"], "clean_mae_mw": cell["clean_mae"], "signed_error_mw": cell["signed_error"],
            "degradation_percent": cell["degradation_percent"], "within_tolerance": cell["within_tolerance"],
        })
        if cell["interval"] is not None:
            metrics = cell["interval"]
            uncertainty[model][scenario] = {
                "status": "ready", "point_run_id": cell["run_id"], "nominal_percent": NOMINAL_PERCENT,
                "calibration_run_id": profiles[model]["run_id"], "calibration_residual_count": profiles[model]["residual_count"],
                "expected_calibration_residuals": config.horizon * config.calibration_folds,
                "metrics": {**metrics, "mean_width_mw": metrics["mean_width"], "mean_winkler_mw": metrics["mean_winkler"]},
            }
        if scenario == "clean":
            runs[model] = {"run": {"run_id": cell["run_id"], "folds": [
                {"issue_at": fold["issue_at"], "points": [{"forecast_mw": point["forecast"], "actual_mw": point["observed"]}
                                                          for point in fold["points"]]} for fold in cell["folds"]
            ]}}
    matrix = {"dataset": {"sha256": series.sha256, "unit": config.unit}, "rows": rows,
              "scenarios": [asdict(scenario) for scenario in SCENARIOS], "uncertainty": uncertainty,
              "mae_tolerance_multiplier": MAE_TOLERANCE_MULTIPLIER, "expected_score_count": config.horizon * config.evaluation_folds,
              "fold_count": config.evaluation_folds, "horizon_hours": config.horizon}
    query = Investigation(question="vulnerability", scenario="outage_recent_6h")
    result = investigate(matrix, lambda model, _: runs.get(model, {}), query,
                         assumptions=("The uploaded series is scored with an assumed one-hour publication lag.", *ASSUMPTIONS[1:]))
    return {key: result[key] for key in ("answer", "groups", "assumptions")}


def analyze(csv: str, config: CustomConfig, progress: Callable[[str, int, int], None]) -> dict:
    series = parse_series(csv, config)
    calibration, final = schedule(len(series.values), config)
    total = len(MODELS) * (len(calibration) + 3 * len(final))
    completed = 0
    models = {}
    cells = []
    identity = {"protocol": PROTOCOL, "dataset_sha256": series.sha256, "config": asdict(config),
                "dependencies": {name: version(name) for name in ("lightgbm", "numpy")}}
    analysis_id = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()

    def fit(model: str, stage: str, origins: tuple[int, ...], outage: str | None = None) -> FitResult:
        nonlocal completed
        label = f"{MODELS[model]} · {stage}"
        progress(label, completed, total)

        def advance() -> None:
            nonlocal completed
            completed += 1
            progress(label, completed, total)

        return fit_origins(series, config, model, origins, advance, outage)

    shock_reason = ("Outcome shocks need a horizon covering all of leads 7–12." if config.horizon < 12 else
                    "Percentage outcome shocks require positive scoring targets on leads 7–12." if any(
                        series.values[issue + lead] <= 0 for issue in final for lead in range(7, 13)) else None)
    for model in MODELS:
        cal_fit = fit(model, "clean calibration", calibration)
        quantiles = calibration_quantiles(series, calibration, cal_fit, config.horizon)
        radii = [radius for _, radius in quantiles] if quantiles else None
        models[model] = {"run_id": f"{analysis_id}:{model}:calibration", "radii": radii,
                         "residual_count": cal_fit.completed * config.horizon,
                         "rank": quantiles[0][0] if quantiles else None,
                         "failed_issue_at": cal_fit.failed_issue_at, "evaluation_ms": cal_fit.elapsed_ms}
        clean = fit(model, "clean final evaluation", final)
        clean_mae = None
        for scenario in SCENARIOS:
            run_id = f"{analysis_id}:{model}:{scenario.id}"
            if clean.folds is None:
                cells.append(_unavailable(model, scenario, "Clean final fitting failed. A matched comparison is unavailable.", clean, config.horizon))
                continue
            if scenario.severity and shock_reason:
                cells.append(_unavailable(model, scenario, shock_reason, None, config.horizon))
                continue
            if scenario.id == "outage_seasonal" and config.horizon >= config.season:
                cells.append(_unavailable(model, scenario, "This preset requires the horizon to be shorter than the seasonal period.", None, config.horizon))
                continue
            run = fit(model, scenario.label, final, scenario.id) if scenario.family == "historical_outage" else clean
            if run.folds is None:
                cell = _unavailable(model, scenario, "The model could not fit this simulated historical outage.", run, config.horizon)
            else:
                cell = _score(series, final, config, model, scenario, clean_mae, run, radii, run_id)
                if scenario.id == "clean":
                    clean_mae = cell["mae"]
            cells.append(cell)
    progress("Preparing matrix and evidence", completed, total)
    return {**identity, "analysis_id": analysis_id, "rows": len(series.values), "first_at": series.timestamps[0].isoformat(),
            "last_at": series.timestamps[-1].isoformat(), "nominal_percent": NOMINAL_PERCENT,
            "tolerance_percent": (MAE_TOLERANCE_MULTIPLIER - 1) * 100, "models": MODELS,
            "calibration": models, "calibration_issues": [series.timestamps[index].isoformat() for index in calibration],
            "last_calibration_target_at": series.timestamps[calibration[-1] + config.horizon].isoformat(),
            "final_issues": [series.timestamps[index].isoformat() for index in final],
            "scenarios": [asdict(scenario) for scenario in SCENARIOS], "cells": cells, "audit": _audit(series, config, cells, models)}


def analyze_exploration(csv: str | None, config: CustomConfig, progress: Callable[[str, int, int], None],
                        reference: dict, scenario: dict) -> dict:
    clean = [cell for cell in reference["cells"] if cell["scenario"] == "clean"]
    for index, cell in enumerate(clean):
        if cell["status"] != "ready":
            continue
        radii = reference["calibration"][cell["model"]]["radii"]
        if radii is not None:
            folds = [{**fold, "points": [{**point, "interval_width": 2 * radii[point["lead"] - 1]}
                                         for point in fold["points"]]} for fold in cell["folds"]]
            clean[index] = {**cell, "folds": folds}

    if scenario["kind"] in OUTCOME_KINDS:
        progress("Scoring saved forecasts", 0, 1)
        stressed = [scored_cell(cell, scenario) for cell in clean]
    else:
        progress("Validating matched inputs", 0, 1)
        if csv is None:
            raise InputError("Supply the original CSV for an outage refit.")
        series = parse_series(csv, config)
        _, final = schedule(len(series.values), config)
        if series.sha256 != reference["dataset_sha256"] or [series.timestamps[i].isoformat() for i in final] != reference["final_issues"]:
            raise InputError("The CSV does not match the selected clean reference.")
        stressed = []
        total = len(clean) * len(final)
        completed = 0
        window = (scenario["newest_age_hours"], scenario["duration_hours"])
        for cell in clean:
            model = cell["model"]
            if cell["status"] != "ready":
                stressed.append(unavailable(model, scenario_id(scenario), "A complete saved clean reference is required."))
                continue

            def advance() -> None:
                nonlocal completed
                completed += 1
                progress(f"{MODELS[model]} outage folds", completed, total)

            fit = fit_origins(series, config, model, final, advance, window)
            if fit.folds is None:
                stressed.append(unavailable(model, scenario_id(scenario), "The outage refit failed.",
                                            fit.completed * config.horizon, fit.failed_issue_at))
            else:
                stressed.append(scored_cell(cell, scenario, refit=fit.folds, elapsed=fit.elapsed_ms))
    meta = {"dataset_sha256": reference["dataset_sha256"], "unit": config.unit, "horizon": config.horizon,
            "fold_count": config.evaluation_folds, "models": reference["models"], "calibration": reference["calibration"]}
    return exploration_report(meta, scenario, clean, stressed)
