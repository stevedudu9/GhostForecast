from dataclasses import replace
from datetime import date
from math import fsum

import numpy as np
import pytest
from fastapi.testclient import TestClient
from hypothesis import given, settings, strategies as st

from ghostforecast import api, comparison
from ghostforecast.calibration import (
    CALIBRATION_ORIGINS, LAST_MATURITY, LAST_TARGET, CalibrationError, CalibrationResults,
    calibration_history, calibration_profile, conformal_radius,
)
from ghostforecast.data import HOUR, DatasetMetadata, DemoDataError, DemoDataset, Observation, load_demo_dataset
from ghostforecast.evaluation import CONFIG, FINAL_ORIGINS, MIN_HISTORY_HOURS, evaluate_model
from ghostforecast.intervals import score_interval, summarize_intervals
from ghostforecast.models import MODEL_ADAPTERS, ModelId
from ghostforecast.survival import SCENARIOS


def synthetic_dataset() -> DemoDataset:
    start = CALIBRATION_ORIGINS[0] - MIN_HISTORY_HOURS * HOUR
    end = FINAL_ORIGINS[-1] + CONFIG.horizon_hours * HOUR
    points = tuple(
        Observation(start + index * HOUR, 5_000 + index % 97 + index / 10)
        for index in range((end - start) // HOUR + 1)
    )
    metadata = DatasetMetadata("synthetic", "synthetic-test", "https://www.eia.gov/", date(2024, 10, 25), "MW")
    return DemoDataset(metadata, points)


def test_finite_sample_rank_and_inclusive_winkler_score() -> None:
    assert conformal_radius(tuple(reversed(range(1, 31)))) == (28, 28)
    with pytest.raises(CalibrationError):
        conformal_radius([10.0] * 8)
    with pytest.raises(CalibrationError):
        conformal_radius([10.0] * 29 + [float("nan")])

    targets = (90, 110, 120, 85)
    points = tuple(score_interval(1, FINAL_ORIGINS[0] + HOUR, 100, 10, target) for target in targets)
    assert [point.covered for point in points] == [True, True, False, False]
    assert [point.winkler_mw for point in points] == [20, 20, 220, 120]
    summary = summarize_intervals(points)
    assert (summary.covered_count, summary.score_count, summary.coverage_percent, summary.coverage_deficit_pp) == (2, 4, 50, 40)
    assert (summary.mean_width_mw, summary.mean_winkler_mw) == (20, 95)
    assert summarize_intervals(points[:2]).coverage_deficit_pp == 0


@settings(max_examples=35, derandomize=True)
@given(errors=st.lists(st.integers(0, 50_000), min_size=9, max_size=75))
def test_exact_order_statistic_is_invariant_to_residual_order(errors) -> None:
    rank = (9 * (len(errors) + 1) + 9) // 10
    returned_rank, radius = conformal_radius(errors)
    assert returned_rank == rank
    assert sum(error < radius for error in errors) < rank <= sum(error <= radius for error in errors)
    assert conformal_radius(tuple(reversed(errors))) == (rank, radius)


@settings(max_examples=15, derandomize=True)
@given(delta=st.integers(1, 25_000))
def test_final_observation_mutations_cannot_change_clean_radii(delta) -> None:
    dataset = synthetic_dataset()
    changed = tuple(
        replace(row, demand_mw=row.demand_mw + delta) if row.timestamp >= FINAL_ORIGINS[0] else row
        for row in dataset.observations
    )
    adapter = MODEL_ADAPTERS[ModelId.SEASONAL_NAIVE]
    first = calibration_history(dataset)
    second = calibration_history(replace(dataset, observations=changed))
    assert first == second
    assert first[-1].timestamp == LAST_TARGET
    assert LAST_MATURITY <= FINAL_ORIGINS[0] - HOUR
    clean_folds = evaluate_model(first, adapter, CALIBRATION_ORIGINS)
    mutated_folds = evaluate_model(second, adapter, CALIBRATION_ORIGINS)
    assert calibration_profile("clean", clean_folds) == calibration_profile("clean", mutated_folds)


def test_every_calibration_origin_gets_only_its_available_history() -> None:
    dataset = synthetic_dataset()
    expected = {
        issue - HOUR: tuple(row.demand_mw for row in dataset.observations if row.timestamp < issue)
        for issue in CALIBRATION_ORIGINS
    }

    class RecordingAdapter:
        def predict(self, history, steps, *, history_end):
            assert tuple(history) == expected[history_end]
            assert steps == 25
            return np.arange(steps)

    forecasts = evaluate_model(calibration_history(dataset), RecordingAdapter(), CALIBRATION_ORIGINS)
    profile = calibration_profile("test-calibration", forecasts)
    assert len(forecasts) == 30 and len(profile.leads) == 24
    assert profile.residual_count == 720
    for fold in forecasts:
        assert fold.train_end_at == fold.issue_at - HOUR
        assert [(row.target_at, row.forecast_mw) for row in fold.points] == [
            (fold.issue_at + lead * HOUR, lead) for lead in range(1, 25)
        ]
    with pytest.raises(CalibrationError, match="30 scheduled"):
        calibration_profile("test-calibration", forecasts[1:])


def test_insufficient_calibration_leaves_point_metrics_available(tmp_path, monkeypatch) -> None:
    dataset = synthetic_dataset()
    model = ModelId.SEASONAL_NAIVE
    point_results = comparison.DemoModelResults(None)
    point_results.evaluate(dataset, model)
    store = CalibrationResults(tmp_path)
    monkeypatch.setattr(api, "model_results", point_results)
    monkeypatch.setattr(api, "calibration_results", store)
    monkeypatch.setattr(api, "_verified_dataset", lambda: dataset)
    route = f"/api/v1/demo/survival/{model}/clean/intervals"
    with TestClient(api.app) as client:
        unprepared = client.get(route).json()
        assert unprepared["status"] == "not_run" and unprepared["metrics"] is None
        incomplete = replace(dataset, observations=tuple(row for row in dataset.observations if row.timestamp != LAST_TARGET))
        assert store.prepare(incomplete, model).profile is None
        failed = client.get(route).json()
        assert failed["status"] == "unavailable"
        assert "targets are missing" in failed["reason"]
        matrix = client.get("/api/v1/demo/survival").json()
        assert matrix["rows"][0]["cells"][0]["scores"]["mae_mw"] > 0
        assert matrix["uncertainty"][model]["clean"]["metrics"] is None

        ready = store.prepare(dataset, model)
        assert ready.profile is not None
        assert CalibrationResults(tmp_path).cached(dataset, model) == ready
        assert client.get(route).json()["metrics"]["score_count"] == 672


def test_pinned_interval_matrix_uses_the_same_calibration_on_all_32_cells(monkeypatch) -> None:
    try:
        dataset = load_demo_dataset()
    except DemoDataError as error:
        if error.code == "DEMO_DATA_MISSING":
            pytest.skip("Prepare the pinned EIA fixture for the real interval benchmark")
        raise
    store = CalibrationResults()
    point_store = comparison.DemoModelResults()
    calibrations = {model: store.cached(dataset, model) for model in ModelId}
    if any(result is None or result.profile is None for result in calibrations.values()):
        pytest.skip("Prepare the saved calibration runs via scripts/calibrate_demo.py")
    monkeypatch.setattr(api, "calibration_results", store)
    monkeypatch.setattr(api, "model_results", point_store)
    root = "/api/v1/demo/survival"
    with TestClient(api.app) as client:
        matrix = client.get(root).json()
        if any(cell["status"] != "ready" for row in matrix["rows"] for cell in row["cells"]):
            pytest.skip("Prepare all saved final model and outage runs")
        assert client.get(f"{root}/seasonal_naive/unlisted/intervals").status_code == 422
        assert matrix["nominal_interval_percent"] == 90
        for model, calibration in calibrations.items():
            profile = calibration.profile
            residuals = [
                sorted(abs(fold.points[index].actual_mw - fold.points[index].forecast_mw) for fold in calibration.folds)
                for index in range(24)
            ]
            radii = [errors[27] for errors in residuals]
            assert radii == [lead.radius_mw for lead in profile.leads]
            clean_bounds = []
            clean_metrics = None
            for scenario in SCENARIOS:
                base = f"{root}/{model}/{scenario.id}"
                prediction = client.get(base).json()["run"]
                result = client.get(f"{base}/intervals")
                result.raise_for_status()
                evaluation = result.json()
                metrics = evaluation["metrics"]
                assert evaluation["status"] == "ready"
                assert evaluation["point_run_id"] == prediction["run_id"]
                assert evaluation["calibration_run_id"] == profile.run_id
                assert evaluation["calibration_residual_count"] == 720
                assert evaluation["calibration_evaluation_ms"] > 0 and evaluation["scoring_ms"] >= 0
                assert matrix["uncertainty"][model][scenario.id]["metrics"] == metrics
                points = []
                for fold, forecast_fold in zip(evaluation["folds"], prediction["folds"], strict=True):
                    assert fold["issue_at"] == forecast_fold["issue_at"]
                    assert fold["metrics"]["score_count"] == 24
                    for point, forecast in zip(fold["points"], forecast_fold["points"], strict=True):
                        radius = radii[point["lead_hour"] - 1]
                        center = forecast.get("corrupted_forecast_mw", forecast["forecast_mw"])
                        score_target = forecast.get("simulated_target_mw", forecast["actual_mw"])
                        assert point["target_at"] == forecast["target_at"]
                        assert point["scoring_target_mw"] == score_target
                        assert point["lower_mw"] == center - radius
                        assert point["upper_mw"] == center + radius
                        points.append(point)
                bounds = [(point["lower_mw"], point["upper_mw"]) for point in points]
                if scenario.family == "clean":
                    clean_bounds = bounds
                    clean_metrics = metrics
                if scenario.family == "outcome_shock" or scenario.is_control:
                    assert bounds == clean_bounds
                if scenario.is_control:
                    assert metrics == clean_metrics
                hits = sum(point["lower_mw"] <= point["scoring_target_mw"] <= point["upper_mw"] for point in points)
                scores = [
                    upper - lower + 20 * (lower - y if y < lower else y - upper if y > upper else 0)
                    for (lower, upper), y in zip(bounds, (point["scoring_target_mw"] for point in points), strict=True)
                ]
                assert metrics["covered_count"] == hits and metrics["score_count"] == 672
                assert metrics["coverage_percent"] == pytest.approx(hits / 672 * 100)
                assert metrics["coverage_deficit_pp"] == pytest.approx(max(0, 90 - hits / 672 * 100))
                assert metrics["mean_winkler_mw"] == pytest.approx(fsum(scores) / 672)
                assert metrics["mean_width_mw"] == clean_metrics["mean_width_mw"]
