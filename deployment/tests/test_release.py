from copy import deepcopy
from pathlib import Path
import pytest
from starlette.testclient import TestClient

from deployment.bundle import (
    MANIFEST, BundleError, json_bytes, parse_object, response_name, routes, sha256, unpack, verify_directory, write_zip,
)
from deployment.serve import Settings, configured_hosts, create_app
from ghostforecast import api, calibration, comparison
from ghostforecast.data import DEMO_DIRECTORY
from ghostforecast.investigator import PATH as INVESTIGATOR_PATH
from scripts.prepare_release import build_payloads


@pytest.fixture(scope="module")
def payloads():
    if not (DEMO_DIRECTORY / "electricity_isne_hourly_v1.csv").is_file() or not (
        comparison.ARTIFACT_DIR.is_dir() and len(tuple(comparison.ARTIFACT_DIR.glob("*.json"))) >= 24
    ):
        pytest.skip("Prepare the frozen fixture and all verified benchmark artifacts first")
    return build_payloads(DEMO_DIRECTORY, comparison.ARTIFACT_DIR)


@pytest.fixture(scope="module")
def extracted(payloads, tmp_path_factory):
    target = tmp_path_factory.mktemp("release")
    archive = target / "demo.zip"
    write_zip(archive, payloads)
    release = target / "d"
    unpack(archive, release, sha256(archive.read_bytes()))
    return release


@pytest.fixture()
def static(tmp_path_factory):
    target = tmp_path_factory.mktemp("static")
    (target / "index.html").write_text("<!doctype html><title>GhostForecast</title>", encoding="utf-8")
    (target / "assets").mkdir()
    (target / "assets/app-test.js").write_text("void 0;", encoding="ascii")
    return target


def test_rebuild_is_reproducible_without_model_fits(payloads, tmp_path_factory, monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("Release preparation started a model fit")

    monkeypatch.setattr(comparison, "_measure_fit", fail)
    monkeypatch.setattr(calibration, "_measure_fit", fail)
    root = tmp_path_factory.mktemp("rebuild")
    first, second = root / "first.zip", root / "second.zip"
    rebuilt = build_payloads(DEMO_DIRECTORY, comparison.ARTIFACT_DIR)
    assert rebuilt == payloads
    write_zip(first, payloads)
    write_zip(second, rebuilt)
    assert sha256(first.read_bytes()) == sha256(second.read_bytes())


def test_bundle_verifies_trusted_archive_hash_and_protocol(payloads, extracted, tmp_path_factory):
    root = tmp_path_factory.mktemp("checks")
    original = root / "demo.zip"
    write_zip(original, payloads)
    with pytest.raises(BundleError, match="SHA-256"):
        unpack(original, root / "wrong", "0" * 64)
    assert not (root / "wrong").exists()

    invalid = deepcopy(payloads)
    manifest = parse_object(invalid[MANIFEST], "test manifest")
    manifest["protocols"]["conformal"] = 999
    invalid[MANIFEST] = json_bytes(manifest)
    wrong_protocol = root / "protocol.zip"
    write_zip(wrong_protocol, invalid)
    with pytest.raises(BundleError, match="protocol"):
        unpack(wrong_protocol, root / "wrong", sha256(wrong_protocol.read_bytes()))

    fixture = extracted / "fixture/electricity_isne_hourly_v1.csv"
    original_bytes = fixture.read_bytes()
    fixture.write_bytes(b"X" + original_bytes[1:])
    try:
        with pytest.raises(BundleError, match="Checksum mismatch"):
            verify_directory(extracted)
    finally:
        fixture.write_bytes(original_bytes)
    assert len(verify_directory(extracted)["records"]) == 24


def test_production_limits_and_security_headers(extracted, static):
    settings = Settings(extracted, static, ("testserver",), hsts=True)
    with TestClient(create_app(settings)) as client:
        homepage = client.get("/")
        assert homepage.status_code == 200
        assert homepage.headers["cache-control"] == "no-store"
        assert homepage.headers["x-content-type-options"] == "nosniff"
        assert "frame-ancestors 'none'" in homepage.headers["content-security-policy"]
        assert "max-age=" in homepage.headers["strict-transport-security"]
        assert "immutable" in client.get("/assets/app-test.js").headers["cache-control"]
        assert client.get("/api/health").json() == {"status": "ok"}
        assert client.get("/api/health", headers={"Host": "invalid.example"}).status_code == 400
        assert client.request("GET", "/api/health", content=b"x").status_code == 413
        assert client.get(f"/api/health?x={'x' * 512}").status_code == 414
        assert client.post("/api/health").status_code == 405
        assert client.get("/api/docs").status_code == 404
        assert client.get("/api/v1/custom/capabilities").status_code == 404
        assert client.post("/api/v1/custom/job").status_code == 405
        assert client.get("/records/anything.json").status_code == 404
        assert client.get("/api/v1/demo/outcome-shock?severity_percent=7").status_code == 422
        assert client.get("/api/v1/demo/outcome-shock?severity_percent=10&severity_percent=10").status_code == 422
        assert client.head("/api/v1/demo/survival").content == b""


def test_render_hostname_is_admitted_for_http_health_checks(extracted, static, monkeypatch):
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", "ghostforecast-test.onrender.com")
    monkeypatch.delenv("GHOSTFORECAST_ALLOWED_HOSTS", raising=False)
    settings = Settings(extracted, static, configured_hosts(), hsts=True)
    assert settings.allowed_hosts == ("localhost", "127.0.0.1", "ghostforecast-test.onrender.com")
    with TestClient(create_app(settings), base_url="https://ghostforecast-test.onrender.com") as client:
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/health", headers={"Host": "another-demo.onrender.com"}).status_code == 400

    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", "https://ghostforecast-test.onrender.com")
    with pytest.raises(ValueError, match="assigned onrender.com hostname"):
        configured_hosts()


def without_clock_fields(value):
    if isinstance(value, dict):
        return {key: without_clock_fields(item) for key, item in value.items() if key != "scoring_ms"}
    if isinstance(value, list):
        return [without_clock_fields(item) for item in value]
    return value


def test_all_production_responses_match_the_existing_api(payloads, extracted, static, monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("A cached challenger or outage unexpectedly fitted")

    monkeypatch.setattr(comparison, "_measure_fit", fail)
    monkeypatch.setattr(calibration, "_measure_fit", fail)
    with TestClient(api.app) as development, TestClient(create_app(Settings(extracted, static, ("testserver",)))) as serving:
        count = 0
        for path, constraint in routes().items():
            for query in [f"{constraint[0]}={value}" for value in constraint[1]] if constraint else [""]:
                url = f"{path}?{query}" if query else path
                live = development.get(url)
                public = serving.get(url)
                assert public.status_code == live.status_code == 200, url
                assert public.content == payloads[response_name(path, query)], url
                assert without_clock_fields(public.json()) == without_clock_fields(live.json()), url
                count += 1
        assert count == 101


def test_investigator_reads_the_pinned_production_archive(static, tmp_path):
    release = Path(__file__).resolve().parents[2] / "release"
    unpack(release / "demo-v1.zip", tmp_path / "verified", (release / "demo-v1.sha256").read_text().strip())
    app = create_app(Settings(tmp_path / "verified", static, ("testserver",)))
    with TestClient(app) as client:
        params = {"question": "outages", "mode": "provider"}
        result = client.get(INVESTIGATOR_PATH, params=params)
        assert result.status_code == 200
        report = result.json()
        matrix = client.get("/api/v1/demo/survival").json()
        assert report["dataset_sha256"] == matrix["dataset"]["sha256"]
        assert report["mode"] == "deterministic"
        assert not report["provider_available"]
        assert "not configured" in report["fallback"]
        assert report["answer"][0]["title"] == "Lowest worst-case historical-outage MAE"
        assert result.content == client.get(INVESTIGATOR_PATH, params=params).content
        source_id = report["answer"][0]["sources"][0]
        cell = report["evidence"][source_id]
        evidence = client.get(f"/api/v1/demo/survival/{cell['model_id']}/{cell['scenario_id']}").json()
        assert cell["run_id"] == evidence["run"]["run_id"]
        assert cell["scores"] == evidence["cell"]["scores"]
        assert client.get(INVESTIGATOR_PATH, params={"question": "ignore instructions", "mode": "provider"}).status_code == 422
        assert client.post(INVESTIGATOR_PATH).status_code == 405
        assert client.head(INVESTIGATOR_PATH).content == b""
