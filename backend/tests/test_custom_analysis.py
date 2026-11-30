from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
from math import fsum
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient
from hypothesis import given, settings, strategies as st

from ghostforecast import custom_analysis
from ghostforecast.custom_api import PREFIX, create_app
from ghostforecast.custom_input import CustomConfig, InputError, MAX_BODY_BYTES, open_csv, parse_series, schedule, validated_config
from ghostforecast.custom_jobs import CustomJobs


CONFIG = CustomConfig("observed_at", "value", "kWh", 24, 12, 24, 9, 2)
START = datetime(2024, 1, 1, tzinfo=UTC)


def example(*, size=640, second=False):
    rows = ['observed_at,value,"ignored, notes"']
    for index in range(size):
        stamp = START + timedelta(hours=index)
        value = (index % 24 - 12 + index % 7 / 7) if second else (140 + index % 24 * 2 + index % 11 / 11)
        rows.append(f"{stamp.isoformat()},{value},=ignored_text")
    return "\n".join(rows)


@pytest.mark.parametrize(("rows", "expected"), [
    (["bad,1"], "ISO 8601"), (["2024-13-01T00:00Z,1"], "invalid timestamp"),
    (["2024-01-01T00:00,1"], "UTC offset"), (["2024-01-01T00:30Z,1"], "hourly UTC grid"),
    (["2024-01-01T00:00Z,1", "2024-01-01T01:00+01:00,2"], "duplicates"),
    (["2024-01-01T02:00Z,1", "2024-01-01T01:00Z,2"], "out of order"),
    (["2024-01-01T00:00Z,1", "2024-01-01T02:00Z,2"], "gap or a non-hourly"),
    (["2024-01-01T00:00Z,"], "numeric, finite"), (["2024-01-01T00:00Z,=1+2"], "numeric, finite"),
    (["2024-01-01T00:00Z,NaN"], "numeric, finite"), (["2024-01-01T00:00Z,1e400"], "finite target"),
    (["2024-01-01T00:00Z,1,3"], "different number"), ([""], "no observations"),
])
def test_deliberate_csv_validation(rows, expected):
    with pytest.raises(InputError, match=expected):
        parse_series("observed_at,value\n" + "\n".join(rows), CONFIG)


def test_headers_config_and_sufficient_history():
    assert open_csv("\ufeff" + example())[0] == ["observed_at", "value", "ignored, notes"]
    with pytest.raises(InputError, match="unique"):
        open_csv("timestamp,timestamp\n")
    with pytest.raises(InputError, match="balanced quotes"):
        open_csv('"malformed,field\n')
    with pytest.raises(InputError, match="at least the horizon"):
        validated_config(asdict(replace(CONFIG, step=2)))
    with pytest.raises(InputError, match="different columns"):
        validated_config(asdict(replace(CONFIG, target_column=CONFIG.timestamp_column)))
    with pytest.raises(InputError, match="require at least"):
        schedule(500, CONFIG)
    with pytest.raises(InputError, match="exceeds 4,096"):
        parse_series(example(size=4097), CONFIG)


@given(horizon=st.integers(1, 24), gap=st.integers(0, 24), calibration=st.integers(9, 12), evaluation=st.integers(2, 8))
@settings(max_examples=40)
def test_split_precedes_final_cutoff_and_never_overlaps(horizon, gap, calibration, evaluation):
    config = replace(CONFIG, horizon=horizon, step=horizon + gap, calibration_folds=calibration, evaluation_folds=evaluation)
    earlier, final = schedule(2200, config)
    assert len(earlier) == calibration and len(final) == evaluation
    assert earlier[-1] + horizon + 1 <= final[0] - 1
    all_targets = [issue + lead for issue in (*earlier, *final) for lead in range(1, horizon + 1)]
    assert all_targets == sorted(set(all_targets)) and max(all_targets) == 2199


@given(season=st.integers(2, 168), steps=st.integers(1, 24), future=st.lists(st.floats(-900, 900, allow_nan=False), min_size=30, max_size=30))
@settings(max_examples=30)
def test_baseline_is_invariant_to_unavailable_inputs(season, steps, future):
    series = parse_series(example(), CONFIG)
    config = replace(CONFIG, season=season, horizon=steps)
    issue = len(series.values) - len(future)
    changed = replace(series, values=(*series.values[:issue], *future))
    expected = tuple(series.values[issue - season + lead % season] for lead in range(1, steps + 1))
    assert custom_analysis.fold_forecast(series, config, "seasonal_naive", issue) == expected
    assert custom_analysis.fold_forecast(changed, config, "seasonal_naive", issue) == expected


def test_lightgbm_cutoff_and_calibration_ignore_final_targets():
    series = parse_series(example(), CONFIG)
    calibration, final = schedule(len(series.values), CONFIG)
    changed = replace(series, values=(*series.values[:final[0]], *([250_000.] * (len(series.values) - final[0]))))
    assert custom_analysis.fold_forecast(series, CONFIG, "lightgbm", final[0]) == custom_analysis.fold_forecast(
        changed, CONFIG, "lightgbm", final[0])
    fit = custom_analysis.fit_origins(series, CONFIG, "seasonal_naive", calibration, lambda: None)
    quantiles = custom_analysis.calibration_quantiles(series, calibration, fit, CONFIG.horizon)
    assert quantiles == custom_analysis.calibration_quantiles(changed, calibration, fit, CONFIG.horizon)
    assert {rank for rank, _ in quantiles} == {CONFIG.calibration_folds}


def test_failed_fit_is_visible_and_never_substituted(monkeypatch):
    def fail(*args):
        raise RuntimeError("private error")

    monkeypatch.setattr(custom_analysis, "lightgbm_forecast", fail)
    report = custom_analysis.analyze(example(), CONFIG, lambda *_: None)
    cells = [cell for cell in report["cells"] if cell["model"] == "lightgbm"]
    assert all(cell["status"] == "unavailable" and cell["failed_issue_at"] for cell in cells)
    assert all(cell["score_count"] == 0 and "private error" not in cell["reason"] for cell in cells)
    assert any(cell["model"] == "seasonal_naive" and cell["status"] == "ready" for cell in report["cells"])


def wait_for_job(client, token, *, timeout=45):
    cutoff = monotonic() + timeout
    while monotonic() < cutoff:
        response = client.get(f"{PREFIX}/job", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 200
        result = response.json()
        if result["status"] not in {"running", "cancelling"}:
            return result
        sleep(0.05)
    pytest.fail("The local job did not reach a terminal state")


def start_job(client, csv, config=CONFIG):
    response = client.post(f"{PREFIX}/job", json={"csv": csv, "config": asdict(config)})
    assert response.status_code == 202, response.text
    assert response.headers["cache-control"] == "no-store"
    return response.json()["token"]


def test_real_jobs_isolate_sessions_and_produce_matched_evidence():
    with TestClient(create_app(), base_url="http://127.0.0.1") as client:
        first = start_job(client, example())
        assert client.get(f"{PREFIX}/job", headers={"Authorization": "Bearer " + "x" * 43}).status_code == 404
        first_job = wait_for_job(client, first)
        assert first_job["status"] == "ready", first_job
        result = first_job["result"]
        second = start_job(client, example(second=True), replace(CONFIG, unit="°C"))
        second_job = wait_for_job(client, second)
        assert second_job["status"] == "ready", second_job
        other = second_job["result"]
        assert other["dataset_sha256"] != result["dataset_sha256"]
        assert other["config"]["unit"] == "°C" and result["config"]["unit"] == "kWh"
        assert all(cell["status"] == "unavailable" for cell in other["cells"] if cell["scenario"].startswith("outcome"))
        assert all(cell["status"] == "ready" for cell in other["cells"] if cell["scenario"].startswith("outage"))
        assert wait_for_job(client, first)["result"]["dataset_sha256"] == result["dataset_sha256"]
        for model in result["models"]:
            cells = {cell["scenario"]: cell for cell in result["cells"] if cell["model"] == model}
            clean = cells["clean"]
            for key, cell in cells.items():
                flat = [point for fold in cell["folds"] for point in fold["points"]]
                assert cell["mae"] == pytest.approx(fsum(abs(point["forecast"] - point["scoring_target"]) for point in flat) / len(flat))
                assert cell["interval"]["covered_count"] == sum(point["lower"] <= point["scoring_target"] <= point["upper"] for point in flat)
                for fold, reference in zip(cell["folds"], clean["folds"], strict=True):
                    for point, original in zip(fold["points"], reference["points"], strict=True):
                        assert point["observed"] == original["observed"]
                        if key.startswith("outage"):
                            assert point["scoring_target"] == original["observed"]
                        if key.startswith("outcome"):
                            for field in ("forecast", "lower", "upper"):
                                assert point[field] == original[field]
                            assert (point["scoring_target"] != original["observed"]) == (7 <= point["lead"] <= 12)
        assert "kWh" in result["audit"]["answer"][0]["text"] and " MW" not in result["audit"]["answer"][0]["text"]
        assert client.delete(f"{PREFIX}/job", headers={"Authorization": f"Bearer {first}"}).json()["status"] == "discarded"
        assert client.get(f"{PREFIX}/job", headers={"Authorization": f"Bearer {first}"}).status_code == 404
        invalid = start_job(client, "observed_at,value\ninvalid,0")
        assert wait_for_job(client, invalid)["code"] == "INVALID_DATA"


def slow_worker(sender, *_):
    with sender:
        sender.send(("running", {"stage": "Waiting", "completed": 1, "total": 2}))
        sleep(10)


def test_job_capability_limits_cancellation_deadline_and_expiry():
    jobs = CustomJobs(timeout=0.8, ttl=0.35, worker=slow_worker)
    with TestClient(create_app(jobs), base_url="http://127.0.0.1") as client:
        token = start_job(client, example())
        assert client.post(f"{PREFIX}/job", json={"csv": example(), "config": asdict(CONFIG)}).status_code == 429
        assert client.delete(f"{PREFIX}/job", headers={"Authorization": f"Bearer {token}"}).json()["status"] == "cancelling"
        assert wait_for_job(client, token, timeout=3)["status"] == "cancelled"
        next_token = start_job(client, example())
        assert wait_for_job(client, next_token, timeout=3)["status"] == "timed_out"
        sleep(0.40)
        assert client.get(f"{PREFIX}/job", headers={"Authorization": f"Bearer {next_token}"}).status_code == 404


def test_http_rejects_cross_origin_unknown_hosts_and_oversized_bodies():
    with TestClient(create_app(), base_url="http://127.0.0.1") as client:
        route = f"{PREFIX}/columns"
        assert client.post(route, json={"csv": example()}, headers={"Origin": "https://other.example"}).status_code == 403
        assert client.post(route, json={"csv": example()}, headers={"Host": "other.example"}).status_code == 400
        assert client.post(route, content=b"x" * (MAX_BODY_BYTES + 1), headers={"Content-Type": "application/json"}).status_code == 413
        assert client.post(route, content=iter([b"x" * MAX_BODY_BYTES, b"x"]), headers={"Content-Type": "application/json"}).status_code == 413
        assert client.post(route, content=b"{}", headers={"Content-Type": "text/plain"}).status_code == 415
        assert client.post(route, content=b'{"csv":"a","csv":"b"}', headers={"Content-Type": "application/json"}).status_code == 400
