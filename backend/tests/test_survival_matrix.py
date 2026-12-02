from math import fsum

import pytest
from fastapi.testclient import TestClient
from hypothesis import given, settings, strategies as st

from ghostforecast import api, comparison
from ghostforecast.data import DemoDataError, load_demo_dataset
from ghostforecast.evaluation import FINAL_ORIGINS, ModelFitError, model_run_id
from ghostforecast.models import ModelId
from ghostforecast.outages import OUTAGE_CONFIGS, InputOutagePreset, historical_outage_run_id
from ghostforecast.survival import (
    SCENARIOS, MatrixCell, MatrixRow, MatrixScores, metric_leaders, summarize_robustness,
)
from test_model_comparison import synthetic_dataset


@settings(max_examples=45, derandomize=True)
@given(
    clean=st.integers(0, 50_000),
    stressed=st.lists(st.integers(0, 60_000), min_size=5, max_size=5),
)
def test_robustness_arithmetic_ignores_clean_and_zero_controls(clean, stressed) -> None:
    def ready(scenario, actual):
        delta = actual - clean
        relative = 100 * delta / clean if clean else None
        metrics = MatrixScores(clean, actual, delta, relative, 0, actual <= 1.25 * clean)
        return MatrixCell(scenario.id, "ready", metrics, evaluation_ms=10)

    stress_values = iter(stressed)
    cells = tuple(ready(scenario, 999_999 if scenario.is_control else next(stress_values)) for scenario in SCENARIOS)
    summary = summarize_robustness(cells)
    assert summary.expected_count == summary.ready_count == 5
    assert summary.exceeds_count == sum(4 * value > 5 * clean for value in stressed)
    assert summary.mean_mae_mw == sum(stressed) / 5
    assert summary.worst_mae_mw == max(stressed)
    assert summary.outage_evaluation_ms == 30
    if clean:
        assert summary.mean_degradation_percent == pytest.approx(100 * (sum(stressed) - 5 * clean) / (5 * clean))
        assert summary.worst_degradation_percent == pytest.approx(100 * (max(stressed) - clean) / clean)
    else:
        assert summary.mean_degradation_percent is None
        assert summary.worst_degradation_percent is None

    partial = summarize_robustness(cells[:-1])
    assert partial.ready_count == 4
    assert partial.exceeds_count == sum(4 * value > 5 * clean for value in stressed[:-1])
    assert partial.mean_mae_mw is partial.worst_mae_mw is None
    assert partial.mean_degradation_percent is partial.worst_degradation_percent is None
    assert partial.outage_evaluation_ms is None


def test_metric_leaders_use_exact_ties_and_bias_magnitude() -> None:
    candidates = {
        ModelId.SEASONAL_NAIVE: MatrixScores(100, 90.03, -9.97, -9.97, -80, True),
        ModelId.AUTO_ETS: MatrixScores(500, 90.04, -409.96, -81.992, 7, True),
        ModelId.AUTO_ARIMA: MatrixScores(0, 90.03, 90.03, None, -7, False),
        ModelId.CHRONOS_BOLT: MatrixScores(500, 120, -380, -76, 9, True),
    }
    rows = []
    for model in ModelId:
        scores = candidates.get(model)
        cells = (MatrixCell("outcome_10", "ready" if scores else "unavailable", scores),)
        rows.append(MatrixRow(model, model.name, cells, summarize_robustness(cells)))
    leaders = metric_leaders(tuple(rows), 0)
    assert leaders["mae"] == (ModelId.SEASONAL_NAIVE, ModelId.AUTO_ARIMA)
    assert leaders["degradation"] == (ModelId.AUTO_ETS,)
    assert leaders["signed_error"] == (ModelId.AUTO_ETS, ModelId.AUTO_ARIMA)


def test_matrix_reads_without_fit_and_marks_missing_and_failed_results(tmp_path, monkeypatch) -> None:
    dataset = synthetic_dataset()
    store = comparison.DemoModelResults(tmp_path)
    model = ModelId.SEASONAL_NAIVE
    clean = store.evaluate(dataset, model)
    assert clean.run is not None

    def fail_outage(*args):
        raise ModelFitError(FINAL_ORIGINS[1], 24)

    monkeypatch.setattr(comparison, "evaluate_outage_forecasts", fail_outage)
    store.historical_outage(dataset, model, InputOutagePreset.RECENT_6H)
    config = OUTAGE_CONFIGS[InputOutagePreset.RECENT_24H]
    id_for_outage = historical_outage_run_id(clean.run.run_id, config)
    (tmp_path / f"outage-{id_for_outage}.json").write_bytes(b"invalid artifact")

    def unexpected_fit(*args):
        pytest.fail("Matrix requests must never acquire a fit lock or start a fit")

    monkeypatch.setattr(store, "evaluate", unexpected_fit)
    monkeypatch.setattr(store, "historical_outage", unexpected_fit)
    monkeypatch.setattr(api, "_verified_dataset", lambda: dataset)
    monkeypatch.setattr(api, "model_results", store)
    root = "/api/v1/demo/survival"
    with TestClient(api.app) as client:
        response = client.get(root)
        assert response.status_code == 200
        assert client.get(f"{root}/seasonal_naive/recent_8h").status_code == 422
        rows = response.json()["rows"]
        assert all(cell["status"] == "not_run" for cell in rows[1]["cells"])
        row = rows[0]
        cells = {cell["scenario_id"]: cell for cell in row["cells"]}
        assert cells["clean"]["status"] == cells["outcome_25"]["status"] == "ready"
        assert cells["outcome_25"]["scores"]["degradation_percent"] is None
        assert cells["outage_none"]["status"] == "not_run"
        assert cells["outage_recent_24h"]["status"] == "unavailable"
        assert "could not be verified" in cells["outage_recent_24h"]["reason"]
        failed = cells["outage_recent_6h"]
        assert failed["status"] == "unavailable"
        assert failed["score_count"] == 24
        assert failed["failed_issue_at"] == "2024-11-26T00:00:00Z"
        detail = client.get(f"{root}/seasonal_naive/outage_recent_6h").json()
        assert detail["cell"] == failed and detail["run"] is None
        assert row["robustness"]["ready_count"] == 2 and row["robustness"]["mean_mae_mw"] is None


def test_pinned_matrix_agrees_with_every_saved_forecast_and_matched_fold(monkeypatch) -> None:
    try:
        dataset = load_demo_dataset()
    except DemoDataError as error:
        if error.code == "DEMO_DATA_MISSING":
            pytest.skip("Prepare the pinned demo fixture to check measured matrix results")
        raise
    for model in ModelId:
        clean_id = model_run_id(dataset, model)
        if not (comparison.ARTIFACT_DIR / f"{clean_id}.json").is_file() or any(
            not (comparison.ARTIFACT_DIR / f"outage-{historical_outage_run_id(clean_id, config)}.json").is_file()
            for config in OUTAGE_CONFIGS.values()
        ):
            pytest.skip("Prepare clean and outage benchmarks to check every measured matrix cell")

    def unexpected_fit(*args):
        pytest.fail("A complete benchmark matrix must be read without fitting")

    store = comparison.DemoModelResults()
    monkeypatch.setattr(store, "evaluate", unexpected_fit)
    monkeypatch.setattr(store, "historical_outage", unexpected_fit)
    monkeypatch.setattr(api, "model_results", store)
    root = "/api/v1/demo/survival"
    references = {}
    with TestClient(api.app) as client:
        response = client.get(root)
        assert response.status_code == 200
        grid = response.json()
        assert grid["dataset"]["sha256"] == dataset.metadata.sha256
        assert grid["expected_score_count"] == 672
        assert grid["mae_tolerance_multiplier"] == 1.25
        assert len(grid["scenarios"]) == 8
        assert len(grid["rows"]) == 5
        for row in grid["rows"]:
            clean_mae = row["cells"][0]["scores"]["mae_mw"]
            stress_mae = []
            stress_relative = []
            exceeds = 0
            for scenario, cell in zip(grid["scenarios"], row["cells"], strict=True):
                scenario_id = scenario["id"]
                result = client.get(f"{root}/{row['model_id']}/{scenario_id}")
                assert result.status_code == 200
                detail = result.json()
                assert cell["status"] == "ready"
                assert cell["run_id"] == detail["cell"]["run_id"] == detail["run"]["run_id"]
                assert cell["score_count"] == 672
                assert cell["scores"] == detail["cell"]["scores"]

                predictions = []
                errors = []
                fold_maes = []
                for fold in detail["run"]["folds"]:
                    fold_errors = [
                        point.get("corrupted_forecast_mw", point["forecast_mw"])
                        - point.get("simulated_target_mw", point["actual_mw"])
                        for point in fold["points"]
                    ]
                    fold_maes.append(fsum(map(abs, fold_errors)) / 24)
                    errors.extend(fold_errors)
                    predictions.extend((fold["issue_at"], fold["train_end_at"], point["target_at"], point["actual_mw"])
                                       for point in fold["points"])
                mae = fsum(map(abs, errors)) / 672
                reference = references.setdefault(scenario_id, (predictions, mae, fold_maes))
                assert predictions == reference[0]
                assert detail["peer_mae_mw"] == pytest.approx(reference[1])
                assert detail["peer_fold_mae_mw"] == pytest.approx(reference[2])
                assert cell["scores"]["mae_mw"] == pytest.approx(mae)
                assert cell["scores"]["signed_error_mw"] == pytest.approx(fsum(errors) / 672)
                if not scenario["is_control"]:
                    stress_mae.append(mae)
                    relative = 100 * (mae - clean_mae) / clean_mae
                    assert cell["scores"]["degradation_percent"] == pytest.approx(relative)
                    stress_relative.append(relative)
                    exceeds += mae > 1.25 * clean_mae
                else:
                    assert mae == clean_mae

            summary = row["robustness"]
            assert summary["ready_count"] == summary["expected_count"] == 5
            assert summary["exceeds_count"] == exceeds
            assert summary["mean_mae_mw"] == pytest.approx(fsum(stress_mae) / 5)
            assert summary["worst_mae_mw"] == pytest.approx(max(stress_mae))
            assert summary["mean_degradation_percent"] == pytest.approx(fsum(stress_relative) / 5)
            assert summary["worst_degradation_percent"] == pytest.approx(max(stress_relative))
        assert {row["model_id"] for row in grid["rows"]} == {model.value for model in ModelId}
