import csv
import math
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from ghostforecast import data
from ghostforecast.api import app
from ghostforecast.evaluation import CONFIG, BaselineRun, FoldResult, ForecastPoint, summarize
from ghostforecast.scenarios import OutcomeShockSeverity, run_outcome_shock


def make_baseline(forecast_mw: float) -> BaselineRun:
    issue = datetime(2024, 11, 25, tzinfo=timezone.utc)
    points = tuple(
        ForecastPoint(lead, issue + timedelta(hours=lead), 100.0, forecast_mw)
        for lead in range(1, 25)
    )
    folds = (FoldResult(issue, issue - timedelta(hours=1), abs(100.0 - forecast_mw), points),)
    metadata = data.DatasetMetadata("test", "digest", "https://www.eia.gov/", date(2024, 11, 25), "MW")
    return BaselineRun(1, "unit-test-baseline", metadata, CONFIG, summarize(folds), folds)


@pytest.mark.parametrize("severity", list(OutcomeShockSeverity))
def test_only_simulated_targets_in_the_frozen_window_change(severity: OutcomeShockSeverity) -> None:
    baseline = make_baseline(90.0)
    original = asdict(baseline)

    result = run_outcome_shock(baseline, severity)
    assert run_outcome_shock(baseline, severity) == result
    assert asdict(baseline) == original

    matched = zip(baseline.folds[0].points, result.folds[0].points, strict=True)
    for clean, shocked in matched:
        assert (clean.lead_hour, clean.target_at, clean.actual_mw, clean.forecast_mw) == (
            shocked.lead_hour, shocked.target_at, shocked.actual_mw, shocked.forecast_mw
        )
        change = severity > 0 and 7 <= clean.lead_hour <= 12
        assert shocked.target_changed == change
        assert shocked.simulated_target_mw == 100 + (severity if change else 0)

    assert result.summary.score_count == 24
    assert result.window_summary.score_count == 6
    assert result.summary.changed_target_count == (6 if severity else 0)
    assert result.summary.clean_mae_mw == baseline.summary.mae_mw
    assert result.summary.stressed_mae_mw == 10 + severity / 4
    if severity == 0:
        assert result.summary.degradation_percent == 0.0
        assert result.folds[0].comparison.stressed_mae_mw == baseline.folds[0].mae_mw


@pytest.mark.parametrize("severity", [OutcomeShockSeverity.ZERO, OutcomeShockSeverity.TEN])
def test_zero_clean_mae_has_no_percentage(severity: OutcomeShockSeverity) -> None:
    result = run_outcome_shock(make_baseline(100.0), severity)
    assert result.summary.clean_mae_mw == 0.0
    assert result.summary.degradation_percent is None
    assert result.summary.mae_change_mw == severity / 4
    assert result.within_tolerance is (severity == 0)


def test_tolerance_includes_exact_boundary() -> None:
    result = run_outcome_shock(make_baseline(90.0), OutcomeShockSeverity.TEN)
    assert result.summary.degradation_percent == 25.0
    assert result.within_tolerance is True


@pytest.mark.parametrize("severity", ["-1", "5", "20", "30", "10.5", "abc", None])
def test_out_of_protocol_severity_is_rejected(severity: str | None) -> None:
    with TestClient(app) as client:
        params = {} if severity is None else {"severity_percent": severity}
        assert client.get("/api/v1/demo/outcome-shock", params=params).status_code == 422


def test_missing_fixture_preserves_status_and_code(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(data, "DEMO_DIRECTORY", tmp_path)
    with TestClient(app) as client:
        response = client.get("/api/v1/demo/outcome-shock", params={"severity_percent": 10})

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "DEMO_DATA_MISSING"


@pytest.mark.parametrize("severity", [0, 10, 25])
def test_pinned_api_matches_independent_decimal_reference(severity: int) -> None:
    fixture = data.DEMO_DIRECTORY / f"{data.DATASET_ID}.csv"
    if not fixture.is_file():
        pytest.skip("Prepare the local EIA fixture to run the shock API reference test")

    with fixture.open(encoding="utf-8", newline="") as source:
        values = {
            datetime.fromisoformat(row["timestamp_utc"]): Decimal(row["demand_mw"])
            for row in csv.DictReader(source)
        }

    with TestClient(app) as client:
        clean_response = client.get("/api/v1/demo/baseline")
        route = f"/api/v1/demo/outcome-shock?severity_percent={severity}"
        shock_response = client.get(route)
        assert shock_response.status_code == 200
        assert client.get(route).content == shock_response.content
        assert client.get("/api/v1/demo/baseline").content == clean_response.content

    baseline = clean_response.json()
    scenario = shock_response.json()
    assert scenario["baseline_run_id"] == baseline["run_id"]
    assert scenario["fold_count"] == 28
    all_errors = []
    window_errors = []
    clean_errors = []
    window_clean_errors = []
    for clean, stressed in zip(baseline["folds"], scenario["folds"], strict=True):
        assert stressed["issue_at"] == clean["issue_at"]
        assert stressed["train_end_at"] == clean["train_end_at"]
        fold_errors = []
        for clean_point, point in zip(clean["points"], stressed["points"], strict=True):
            target = datetime.fromisoformat(point["target_at"])
            in_window = 7 <= point["lead_hour"] <= 12
            actual = values[target]
            expected_target = actual * (Decimal(1) + Decimal(severity) / 100) if in_window else actual
            forecast = values[target - timedelta(days=7)]
            assert {key: point[key] for key in clean_point} == clean_point
            assert Decimal(str(point["actual_mw"])) == actual
            assert Decimal(str(point["simulated_target_mw"])) == expected_target
            assert point["target_changed"] is (severity != 0 and in_window)
            error = abs(expected_target - forecast)
            clean_error = abs(actual - forecast)
            fold_errors.append(error)
            clean_errors.append(clean_error)
            if in_window:
                window_errors.append(error)
                window_clean_errors.append(clean_error)
        assert stressed["comparison"]["stressed_mae_mw"] == pytest.approx(float(sum(fold_errors) / 24))
        all_errors.extend(fold_errors)

    expected_clean = sum(clean_errors) / 672
    expected_stressed = sum(all_errors) / 672
    expected_change = (expected_stressed - expected_clean) / expected_clean * 100
    assert scenario["summary"]["score_count"] == 672
    assert scenario["summary"]["changed_target_count"] == (168 if severity else 0)
    assert scenario["summary"]["clean_mae_mw"] == baseline["summary"]["mae_mw"]
    assert math.isclose(scenario["summary"]["stressed_mae_mw"], float(expected_stressed), rel_tol=1e-13)
    assert scenario["summary"]["degradation_percent"] == pytest.approx(float(expected_change), abs=1e-12)
    assert scenario["window_summary"]["score_count"] == 168
    assert scenario["window_summary"]["clean_mae_mw"] == pytest.approx(float(sum(window_clean_errors) / 168))
    assert scenario["window_summary"]["stressed_mae_mw"] == pytest.approx(float(sum(window_errors) / 168))
    assert scenario["within_tolerance"] is (expected_stressed <= Decimal("1.25") * expected_clean)
