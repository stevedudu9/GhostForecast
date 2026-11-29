import hashlib
import json
import math
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from ghostforecast import data
from ghostforecast.api import app


@pytest.mark.parametrize("problem", ["missing", "checksum", "gap", "duplicate", "blank", "nonfinite"])
def test_invalid_or_missing_fixture_returns_503(tmp_path, monkeypatch, problem) -> None:
    monkeypatch.setattr(data, "DEMO_DIRECTORY", tmp_path)
    first = "2024-07-08T00:00:00Z,15000"
    last = "2024-07-08T01:00:00Z,15001"
    if problem == "gap":
        last = "2024-07-08T02:00:00Z,15001"
    elif problem == "duplicate":
        last = first
    elif problem == "blank":
        last = "2024-07-08T01:00:00Z,"
    elif problem == "nonfinite":
        last = "2024-07-08T01:00:00Z,NaN"

    content = f"timestamp_utc,demand_mw\n{first}\n{last}\n".encode()
    if problem != "missing":
        (tmp_path / f"{data.DATASET_ID}.csv").write_bytes(content)
    manifest = {
        "dataset_id": data.DATASET_ID,
        "source": {"url": "https://www.eia.gov/", "retrieved_at": "2026-11-29"},
        "fixture": {
            "sha256": "incorrect" if problem == "checksum" else hashlib.sha256(content).hexdigest(),
            "unit": "MW",
            "frequency_hours": 1,
            "first_hour_ending_utc": "2024-07-08T00:00:00Z",
            "last_hour_ending_utc": "2024-07-08T01:00:00Z",
            "row_count": 2,
        },
    }
    (tmp_path / f"{data.DATASET_ID}.json").write_text(json.dumps(manifest), encoding="utf-8")

    with TestClient(app) as client:
        response = client.get("/api/v1/demo/baseline")
        assert client.get("/api/health").status_code == 200

    expected_code = "DEMO_DATA_MISSING" if problem == "missing" else "DEMO_DATA_INVALID"
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == expected_code


def test_pinned_result_matches_independent_weekly_reference() -> None:
    if not (data.DEMO_DIRECTORY / f"{data.DATASET_ID}.csv").is_file():
        pytest.skip("Prepare the local EIA fixture to run the end-to-end API test")

    dataset = data.load_demo_dataset()
    values = {observation.timestamp: observation.demand_mw for observation in dataset.observations}
    with TestClient(app) as client:
        response = client.get("/api/v1/demo/baseline")
        assert response.status_code == 200
        run = response.json()
        assert client.get("/api/v1/demo/baseline").json() == run

    assert run["dataset"]["sha256"] == dataset.metadata.sha256
    assert run["config"]["availability_lag_hours"] == 1
    assert (run["summary"]["fold_count"], run["summary"]["score_count"]) == (28, 672)
    errors = []
    for fold_index, fold in enumerate(run["folds"]):
        issue = datetime(2024, 11, 25, tzinfo=timezone.utc) + timedelta(days=fold_index)
        assert datetime.fromisoformat(fold["issue_at"]) == issue
        assert datetime.fromisoformat(fold["train_end_at"]) == issue - data.HOUR
        assert len(fold["points"]) == 24
        fold_errors = []
        for lead, point in enumerate(fold["points"], start=1):
            target = issue + lead * data.HOUR
            reference = values[target - timedelta(days=7)]
            assert datetime.fromisoformat(point["target_at"]) == target
            assert point["lead_hour"] == lead
            assert point["actual_mw"] == values[target]
            assert point["forecast_mw"] == reference
            fold_errors.append(abs(values[target] - reference))
        assert fold["mae_mw"] == math.fsum(fold_errors) / 24
        errors.extend(fold_errors)

    assert run["summary"]["mae_mw"] == math.fsum(errors) / 672
