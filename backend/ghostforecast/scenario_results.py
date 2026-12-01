"""Score an exploratory column against matched clean folds without changing the benchmark."""

import hashlib
from math import fsum, isfinite

from .investigator import Investigation, investigate
from .scenario_compiler import OUTCOME_KINDS, canonical, scenario_id
from .statistical import ALPHA, MAE_TOLERANCE_MULTIPLIER, NOMINAL_PERCENT, increased_target, interval_components


ASSUMPTIONS = (
    "This user-defined scenario is exploratory. It does not enter the frozen benchmark or its rankings.",
    "Scores use matched final folds and the existing information cutoffs. The clean calibration remains fixed.",
    "Stress outcomes describe sensitivity, not causal effects or probabilities. Coverage is empirical under time dependence and shift.",
)


def unavailable(model: str, scenario: str, reason: str, count: int = 0, issue: str | None = None) -> dict:
    return {"model": model, "scenario": scenario, "status": "unavailable", "reason": reason,
            "score_count": count, "failed_issue_at": issue, "evaluation_ms": None}


def _label(scenario: dict) -> tuple[str, str]:
    kind = scenario["kind"]
    if kind in OUTCOME_KINDS:
        unit = "%" if kind == "multiplicative" else f" {scenario['unit']}"
        return "outcome_shock", f"{scenario['severity']:+g}{unit} · leads {scenario['first_lead']}–{scenario['last_lead']}"
    newest, duration = scenario["newest_age_hours"], scenario["duration_hours"]
    return "historical_outage", f"{duration} h outage · cutoff ages {newest}–{newest + duration - 1} h"


def scored_cell(clean: dict, scenario: dict, *, refit: tuple | None = None, elapsed: float = 0) -> dict:
    model, sid = clean["model"], scenario_id(scenario)
    if clean["status"] != "ready":
        return unavailable(model, sid, "A complete saved clean reference is required.")
    outcome = scenario["kind"] in OUTCOME_KINDS
    if not outcome and refit is None:
        raise ValueError("An outage requires a matching set of refitted forecasts.")
    proportional = scenario["kind"] == "multiplicative"
    severity = scenario.get("severity", 0)
    errors, widths, winklers, folds = [], [], [], []
    hits = affected = 0
    for index, fold in enumerate(clean["folds"]):
        points, fold_errors = [], []
        forecasts = (tuple(point["forecast"] for point in fold["points"]) if outcome else refit[index])
        for point, prediction in zip(fold["points"], forecasts, strict=True):
            change = outcome and bool(severity) and scenario["first_lead"] <= point["lead"] <= scenario["last_lead"]
            observed = target = point["observed"]
            if change:
                if proportional and observed <= 0:
                    return unavailable(model, sid, "Percentage shocks require positive targets throughout the selected window. Use an additive shock for signed data.")
                target = increased_target(observed, severity) if proportional else observed + severity
                affected += 1
            error = prediction - target
            errors.append(error)
            fold_errors.append(error)
            lower, upper, covered = point["lower"], point["upper"], None
            width = point.get("interval_width")
            if width is not None:
                if outcome:
                    covered = lower <= target <= upper
                    winkler = width + (2 / ALPHA) * max(lower - target, target - upper, 0)
                else:
                    lower, upper, covered, _, winkler = interval_components(prediction, width / 2, target)
                widths.append(width)
                winklers.append(winkler)
                hits += covered
            points.append({**point, "forecast": prediction, "scoring_target": target, "lower": lower, "upper": upper, "covered": covered})
        folds.append({**fold, "mae": fsum(map(abs, fold_errors)) / len(fold_errors), "points": points})
    count = len(errors)
    mae = fsum(map(abs, errors)) / count
    coverage = 100 * hits / count
    run_id = hashlib.sha256(canonical({"clean": clean["run_id"], "scenario": scenario})).hexdigest()
    degradation = 100 * (mae - clean["mae"]) / clean["mae"] if clean["mae"] else None
    return {"model": model, "scenario": sid, "run_id": run_id, "status": "ready", "mae": mae, "clean_mae": clean["mae"],
            "signed_error": fsum(errors) / count, "score_count": count, "evaluation_ms": elapsed, "folds": folds,
            "affected_count": affected if outcome else scenario["duration_hours"] * len(folds),
            "degradation_percent": degradation if degradation is not None and isfinite(degradation) else None,
            "within_tolerance": mae <= MAE_TOLERANCE_MULTIPLIER * clean["mae"],
            "interval": {"coverage_percent": coverage, "covered_count": hits, "score_count": count,
                         "coverage_deficit_pp": max(0, NOMINAL_PERCENT - coverage), "mean_width": fsum(widths) / count,
                         "mean_winkler": fsum(winklers) / count} if len(widths) == count else None}


def exploration_report(meta: dict, scenario: dict, clean: list[dict], stressed: list[dict]) -> dict:
    sid = scenario_id(scenario)
    family, label = _label(scenario)
    scenarios = [{"id": "clean", "label": "Clean", "family": "clean", "is_control": True},
                 {"id": sid, "label": label, "family": family, "is_control": scenario.get("severity") == 0}]
    rows, uncertainty = [], {}
    for model, name in meta["models"].items():
        baseline = next(cell for cell in clean if cell["model"] == model)
        selected = next(cell for cell in stressed if cell["model"] == model)
        entries = []
        uncertainty[model] = {}
        for cell in (baseline, selected):
            cid = cell["scenario"]
            entry = {"scenario_id": cid, "status": cell["status"], "score_count": cell["score_count"]}
            entries.append(entry)
            if cell["status"] != "ready":
                continue
            entry.update(run_id=cell["run_id"], evaluation_ms=cell["evaluation_ms"], scores={
                "mae_mw": cell["mae"], "clean_mae_mw": cell["clean_mae"], "signed_error_mw": cell["signed_error"],
                "within_tolerance": cell["within_tolerance"], "degradation_percent": cell["degradation_percent"],
            })
            if metrics := cell["interval"]:
                calibration = meta["calibration"][model]
                uncertainty[model][cid] = {
                    "status": "ready", "point_run_id": cell["run_id"], "nominal_percent": NOMINAL_PERCENT,
                    "calibration_run_id": calibration["run_id"], "calibration_residual_count": calibration["residual_count"],
                    "expected_calibration_residuals": calibration["residual_count"],
                    "metrics": {**metrics, "mean_width_mw": metrics["mean_width"], "mean_winkler_mw": metrics["mean_winkler"]},
                }
        rows.append({"model_id": model, "label": name, "cells": entries})
    matrix = {"dataset": {"sha256": meta["dataset_sha256"], "unit": meta["unit"]}, "rows": rows, "scenarios": scenarios,
              "uncertainty": uncertainty, "mae_tolerance_multiplier": MAE_TOLERANCE_MULTIPLIER,
              "expected_score_count": meta["fold_count"] * meta["horizon"],
              "fold_count": meta["fold_count"], "horizon_hours": meta["horizon"]}
    audit = investigate(matrix, lambda *_: {}, Investigation(question="reliability", priority="scenario", scenario=sid),
                        assumptions=ASSUMPTIONS)
    return {**meta, "scenario": scenario, "scenarios": scenarios, "cells": [*clean, *stressed],
            "nominal_percent": NOMINAL_PERCENT, "tolerance_percent": 100 * (MAE_TOLERANCE_MULTIPLIER - 1),
            "audit": {key: audit[key] for key in ("answer", "groups", "assumptions")}}
