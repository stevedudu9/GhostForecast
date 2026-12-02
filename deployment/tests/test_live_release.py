import os
from pathlib import Path
from time import monotonic, sleep

import pytest
from starlette.testclient import TestClient

from deployment.bundle import response_name, routes, unpack
from deployment.serve import CUSTOM_PREFIX, Settings
from deployment.serve_live import create_live_app, validate_origin
from ghostforecast.custom_input import MAX_BODY_BYTES
from ghostforecast.custom_jobs import CustomJobs


ORIGIN = "http://127.0.0.1:8080"
HEADERS = {"Origin": ORIGIN}
CONFIG = {"timestamp_column": "time", "target_column": "target", "unit": "µg/m³", "season": 24,
          "horizon": 12, "step": 24, "calibration_folds": 10, "evaluation_folds": 4}
PAYLOAD = {"csv": "time,target\n2024-01-01T00:00Z,1", "config": CONFIG}


@pytest.fixture(scope="module")
def live_settings(tmp_path_factory):
    release = Path(__file__).resolve().parents[2] / "release"
    temporary = tmp_path_factory.mktemp("combined")
    static = temporary / "static"
    static.mkdir()
    (static / "index.html").write_text("<title>GhostForecast</title>", encoding="utf-8")
    bundle = temporary / "bundle"
    unpack(release / "demo-v1.zip", bundle, (release / "demo-v1.sha256").read_text().strip())
    return Settings(bundle, static, ("127.0.0.1",))


def await_status(client, identifier, *, timeout):
    headers = {"Authorization": f"Bearer {identifier}"}
    until = monotonic() + timeout
    while monotonic() < until:
        response = client.get(f"{CUSTOM_PREFIX}/job", headers=headers)
        assert response.status_code == 200
        status = response.json()
        if status["status"] not in ("running", "cancelling"):
            return status
        sleep(0.05)
    pytest.fail("The job did not reach a terminal state")


@pytest.mark.parametrize("invalid", ["http://demo.example", "https://wrong.example", "https://demo.example/",
                                      "https://user@demo.example", "https://demo.example:443", "https://demo.example?x=1"])
def test_external_origins_require_exact_allowed_https_origin(invalid):
    with pytest.raises(ValueError, match="GHOSTFORECAST_PUBLIC_ORIGIN"):
        validate_origin(invalid, ("demo.example",))


def test_combined_image_serves_verified_artifacts_and_mounts_only_custom_routes(live_settings):
    app = create_live_app(live_settings, ORIGIN)
    assert validate_origin("https://demo.example", ("demo.example",)) == "https://demo.example"
    with TestClient(app, base_url=ORIGIN) as client:
        assert client.get("/").status_code == 200
        assert client.get("/api/health").json() == {"status": "ok"}
        assert client.get("/api/v1/demo/investigator").json()["mode"] == "deterministic"
        count = 0
        for path, constraint in routes().items():
            queries = [f"{constraint[0]}={item}" for item in constraint[1]] if constraint else [""]
            for query in queries:
                response = client.get(f"{path}?{query}" if query else path)
                assert response.content == (live_settings.bundle / response_name(path, query)).read_bytes()
                count += 1
        assert count == 102
        assert client.post("/api/v1/demo/survival", json=PAYLOAD).status_code == 405
        assert client.get(f"{CUSTOM_PREFIX}/docs").status_code == 404
        assert client.get(f"{CUSTOM_PREFIX}/capabilities").json()["timeout_seconds"] == 45
        assert client.post(f"{CUSTOM_PREFIX}/capabilities", json=PAYLOAD, headers=HEADERS).status_code == 405
        assert client.post(f"{CUSTOM_PREFIX}/columns", json={"csv": PAYLOAD["csv"]}, headers=HEADERS).json() == {"columns": ["time", "target"]}


def test_origin_capability_and_payload_policy(live_settings):
    with TestClient(create_live_app(live_settings, ORIGIN), base_url=ORIGIN) as client:
        path = f"{CUSTOM_PREFIX}/job"
        assert client.post(path, json=PAYLOAD).status_code == 403
        assert client.post(path, json=PAYLOAD, headers={"Origin": "https://another.example"}).status_code == 403
        assert client.post(path, json=PAYLOAD, headers={**HEADERS, "Sec-Fetch-Site": "cross-site"}).status_code == 403
        assert client.get(f"{path}?token=secret").status_code == 422
        assert client.post(path, content=iter([b"x" * MAX_BODY_BYTES, b"x"]),
                           headers={**HEADERS, "Content-Type": "application/json"}).status_code == 413
        assert client.post(path, json={**PAYLOAD, "csv": "time,target\ninvalid,private_marker"}, headers=HEADERS).status_code == 202
        assert client.delete(path, headers=HEADERS).status_code == 404
        assert client.get(path).status_code == 404
        assert client.request("GET", path, content=b"body").status_code == 413
        assert client.get(path, headers={"Host": "unapproved.example"}).status_code == 400


def abrupt_worker(_sender, _csv, _config):
    os._exit(27)


def test_abrupt_worker_exits_do_not_hold_the_single_execution_slot(live_settings):
    jobs = CustomJobs(worker=abrupt_worker)
    with TestClient(create_live_app(live_settings, ORIGIN, jobs=jobs), base_url=ORIGIN) as client:
        path = f"{CUSTOM_PREFIX}/job"
        for _ in range(4):
            submitted = client.post(path, json=PAYLOAD, headers=HEADERS)
            assert submitted.status_code == 202
            # Windows uses spawn. Let the app's configured deadline govern slow process startup.
            result = await_status(client, submitted.json()["token"], timeout=jobs.timeout + 5)
            assert (result["status"], result.get("code")) == ("failed", "WORKER_EXIT")
            assert jobs.active is None
        assert client.post(path, json=PAYLOAD, headers=HEADERS).status_code == 429
        excluded = client.get(path, headers={"Authorization": "Bearer " + "x" * 43})
        assert excluded.status_code == 404
        assert excluded.headers["cache-control"] == "no-store"
    assert not jobs.jobs


def test_logging_boundary_keeps_backend_exception_details_private(live_settings, monkeypatch, caplog):
    jobs = CustomJobs()

    def fail(*args):
        raise RuntimeError("private_spreadsheet_cell_and_bearer_value")

    monkeypatch.setattr(jobs, "start", fail)
    with TestClient(create_live_app(live_settings, ORIGIN, jobs=jobs), base_url=ORIGIN) as client:
        failure = client.post(f"{CUSTOM_PREFIX}/job", json=PAYLOAD, headers=HEADERS)
        assert failure.status_code == 500
        assert failure.headers["cache-control"] == "no-store"
        assert "private_spreadsheet_cell_and_bearer_value" not in failure.text + caplog.text
        assert "Custom analysis request failed unexpectedly." in caplog.text
