from dataclasses import replace
from datetime import date
from math import fsum

import numpy as np
import pytest
from fastapi.testclient import TestClient
from hypothesis import given, settings, strategies as st
from threadpoolctl import threadpool_limits

from ghostforecast import api, comparison
from ghostforecast.data import HOUR, DatasetMetadata, DemoDataError, DemoDataset, Observation, load_demo_dataset
from ghostforecast.evaluation import FINAL_ORIGINS, MIN_HISTORY_HOURS, evaluate_model, model_run_id
from ghostforecast.models import MODEL_ADAPTERS, ModelId


def synthetic_dataset() -> DemoDataset:
    start = FINAL_ORIGINS[0] - MIN_HISTORY_HOURS * HOUR
    length = (FINAL_ORIGINS[-1] - start) // HOUR + 25
    points = tuple(Observation(start + index * HOUR, 5000 + index % 168) for index in range(length))
    metadata = DatasetMetadata("synthetic", "synthetic-digest", "https://www.eia.gov/", date(2024, 11, 25), "MW")
    return DemoDataset(metadata, points)


@pytest.mark.parametrize("model_id", [ModelId.AUTO_ETS, ModelId.AUTO_ARIMA])
def test_daily_adapters_are_finite_and_repeatable(model_id: ModelId) -> None:
    adapter = MODEL_ADAPTERS[model_id]
    index = np.arange(14 * 24)
    history = 9000 + index + 350 * np.sin(index * np.pi / 12)

    with threadpool_limits(limits=1, user_api="blas"):
        first = adapter.predict(history, 25)
        second = adapter.predict(history, 25)

    assert adapter.season_hours == 24
    assert first.shape == (25,)
    assert np.isfinite(first).all()
    np.testing.assert_array_equal(first, second)


@settings(max_examples=15, derandomize=True)
@given(model_id=st.sampled_from(list(ModelId)), delta=st.integers(1, 700))
def test_every_adapter_receives_only_the_available_prefix(model_id: ModelId, delta: int) -> None:
    dataset = synthetic_dataset()
    issue = FINAL_ORIGINS[0]
    expected = [point.demand_mw for point in dataset.observations if point.timestamp <= issue - HOUR]
    shifted = tuple(
        replace(point, demand_mw=point.demand_mw + delta) if point.timestamp >= issue else point
        for point in dataset.observations
    )

    class RecordingAdapter:
        def predict(self, history, steps, *, history_end):
            assert steps == 25
            assert history_end == issue - HOUR
            assert list(history) == expected
            return np.full(steps, history[-1])

    adapter = RecordingAdapter()
    adapter.model_id = model_id
    adapter.season_hours = MODEL_ADAPTERS[model_id].season_hours
    first, = evaluate_model(dataset.observations, adapter, (issue,))
    second, = evaluate_model(shifted, adapter, (issue,))

    assert first.train_end_at == second.train_end_at == issue - HOUR
    assert [point.forecast_mw for point in first.points] == [point.forecast_mw for point in second.points]
    assert [point.target_at for point in first.points] == [issue + lead * HOUR for lead in range(1, 25)]
    assert all(after.actual_mw == before.actual_mw + delta for before, after in zip(first.points, second.points, strict=True))


def test_saved_success_is_reused_and_matches_the_model_identity(tmp_path, monkeypatch) -> None:
    dataset = synthetic_dataset()
    model = ModelId.SEASONAL_NAIVE
    original = comparison.DemoModelResults(tmp_path).evaluate(dataset, model)
    key = model_run_id(dataset, model)
    assert (tmp_path / f"{key}.json").is_file()
    assert original.run is not None and original.run.run_id == key

    def unexpected_fit(*args):
        pytest.fail("A completed persisted evaluation should be reused")

    monkeypatch.setattr(comparison, "_fit_model", unexpected_fit)
    assert comparison.DemoModelResults(tmp_path).evaluate(dataset, model) == original


def test_failed_fit_is_unavailable_and_does_not_replace_the_reference(monkeypatch) -> None:
    class FailsAfterOneOrigin:
        def forecast(self, y, h):
            if len(y) > MIN_HISTORY_HOURS:
                raise RuntimeError("Test-only model failure")
            return {"mean": np.full(h, y[-1])}

    failed_id = ModelId.AUTO_ETS
    adapter = replace(MODEL_ADAPTERS[failed_id], factory=lambda **_: FailsAfterOneOrigin())
    monkeypatch.setitem(MODEL_ADAPTERS, failed_id, adapter)
    monkeypatch.setattr(api, "_verified_dataset", synthetic_dataset)
    monkeypatch.setattr(api, "model_results", comparison.DemoModelResults(None))

    with TestClient(api.app) as client:
        clean = client.get("/api/v1/demo/models/auto_ets").json()
        shocked = client.get("/api/v1/demo/models/auto_ets/outcome-shock?severity_percent=25").json()
        baseline = client.get("/api/v1/demo/models/seasonal_naive").json()
        assert client.get("/api/v1/demo/models/unknown").status_code == 422
        assert client.get("/api/v1/demo/models/seasonal_naive/outcome-shock?severity_percent=20").status_code == 422

    for entry in (clean, shocked):
        failure = entry["execution"]
        assert failure["status"] == "unavailable"
        assert failure["score_count"] == 24
        assert failure["expected_score_count"] == 672
        assert failure["failed_issue_at"] == "2024-11-26T00:00:00Z"
    assert clean["run"] is None and shocked["outcome"] is None
    assert baseline["execution"]["status"] == "ready"


def test_pinned_api_aligns_every_model_and_shock(monkeypatch) -> None:
    try:
        dataset = load_demo_dataset()
    except DemoDataError as error:
        if error.code == "DEMO_DATA_MISSING":
            pytest.skip("Prepare the pinned demo fixture to verify measured results")
        raise

    for model_id in (ModelId.AUTO_ETS, ModelId.AUTO_ARIMA, ModelId.LIGHTGBM):
        if not (comparison.ARTIFACT_DIR / f"{model_run_id(dataset, model_id)}.json").is_file():
            pytest.skip("Generate the benchmark with scripts/evaluate_model_benchmark.py")

    monkeypatch.setattr(api, "model_results", comparison.DemoModelResults())
    reference = None
    reference_targets: dict[int, list[float]] = {}
    with TestClient(api.app) as client:
        for model_id in ModelId:
            clean_response = client.get(f"/api/v1/demo/models/{model_id}")
            clean_response.raise_for_status()
            clean = clean_response.json()
            assert clean["execution"]["status"] == "ready"
            assert clean["execution"]["score_count"] == 672
            assert clean["execution"]["evaluation_ms"] >= 0
            baseline = clean["run"]
            rows = [point for fold in baseline["folds"] for point in fold["points"]]
            keys = [(fold["issue_at"], fold["train_end_at"], point["lead_hour"], point["target_at"], point["actual_mw"])
                    for fold in baseline["folds"] for point in fold["points"]]
            assert baseline["summary"]["mae_mw"] == pytest.approx(fsum(abs(p["actual_mw"] - p["forecast_mw"]) for p in rows) / 672)
            errors = [point["forecast_mw"] - point["actual_mw"] for point in rows]
            assert clean["signed_errors"]["mean_forecast_error_mw"] == pytest.approx(fsum(errors) / 672)
            assert clean["signed_errors"]["overforecast_count"] == sum(error > 0 for error in errors)
            if reference is None:
                reference = keys
                assert baseline == client.get("/api/v1/demo/baseline").json()
            assert keys == reference
            assert client.get(f"/api/v1/demo/models/{model_id}").json() == clean

            for severity in (0, 10, 25):
                response = client.get(f"/api/v1/demo/models/{model_id}/outcome-shock", params={"severity_percent": severity})
                response.raise_for_status()
                wrapped = response.json()
                outcome = wrapped["outcome"]
                assert wrapped["scoring_ms"] >= 0
                assert outcome["baseline_run_id"] == baseline["run_id"]
                assert [(fold["issue_at"], fold["train_end_at"]) for fold in outcome["folds"]] == [
                    (fold["issue_at"], fold["train_end_at"]) for fold in baseline["folds"]
                ]
                shocked_rows = [point for fold in outcome["folds"] for point in fold["points"]]
                for point, shocked in zip(rows, shocked_rows, strict=True):
                    assert {key: shocked[key] for key in point} == point
                    multiplier = (100 + severity) / 100 if 7 <= shocked["lead_hour"] <= 12 else 1
                    assert shocked["simulated_target_mw"] == pytest.approx(point["actual_mw"] * multiplier)
                simulated = [point["simulated_target_mw"] for point in shocked_rows]
                assert simulated == reference_targets.setdefault(severity, simulated)
                expected = fsum(abs(target - point["forecast_mw"]) for target, point in zip(simulated, rows, strict=True)) / 672
                assert outcome["summary"]["stressed_mae_mw"] == pytest.approx(expected)
                affected = [point for point in shocked_rows if 7 <= point["lead_hour"] <= 12]
                clean_window = [point["forecast_mw"] - point["actual_mw"] for point in affected]
                stressed_window = [point["forecast_mw"] - point["simulated_target_mw"] for point in affected]
                diagnostics = wrapped["diagnostics"]
                all_stressed_errors = [point["forecast_mw"] - target for point, target in zip(rows, simulated, strict=True)]
                assert diagnostics["stressed"]["mean_forecast_error_mw"] == pytest.approx(fsum(all_stressed_errors) / 672)
                assert diagnostics["affected_clean"]["mean_forecast_error_mw"] == pytest.approx(fsum(clean_window) / 168)
                assert diagnostics["affected_stressed"]["mean_forecast_error_mw"] == pytest.approx(fsum(stressed_window) / 168)
                assert diagnostics["affected_stressed"]["overforecast_count"] == sum(error > 0 for error in stressed_window)
                assert diagnostics["affected_improved_count"] == sum(abs(stressed) < abs(clean) for clean, stressed in zip(clean_window, stressed_window, strict=True))
                assert diagnostics["affected_worsened_count"] == sum(abs(stressed) > abs(clean) for clean, stressed in zip(clean_window, stressed_window, strict=True))
                if severity == 0:
                    assert outcome["summary"]["stressed_mae_mw"] == baseline["summary"]["mae_mw"]
                    assert diagnostics["clean"] == diagnostics["stressed"]
                    assert diagnostics["affected_worsened_count"] == 0
