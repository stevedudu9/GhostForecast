import json
from math import fsum
from pathlib import Path
from zipfile import ZipFile

from deployment.bundle import MODELS, SCENARIOS, response_name
from scripts.restore_stable_benchmark import stable_archive

ROOT = Path(__file__).resolve().parents[2]
BASE = "/api/v1/demo"
MODEL = "chronos_bolt"


def test_original_artifacts_and_metrics_match_stable_release_byte_for_byte():
    with stable_archive() as old, ZipFile(ROOT / "release/demo-v1.zip") as new:
        stable = json.loads(old.read("manifest.json"))
        expanded = json.loads(new.read("manifest.json"))
        assert stable["protocols"] == expanded["protocols"]
        assert stable["dataset_sha256"] == expanded["dataset_sha256"]
        assert stable["training_dependencies"] == expanded["training_dependencies"]
        changed = {response_name(f"{BASE}/survival"), response_name(f"{BASE}/vulnerability-search/defaults")}
        for name in stable["files"]:
            if name not in changed:
                assert old.read(name) == new.read(name), name
        before = json.loads(old.read(response_name(f"{BASE}/survival")))
        after = json.loads(new.read(response_name(f"{BASE}/survival")))
        assert after["rows"][:-1] == before["rows"]
        assert {model: after["uncertainty"][model] for model in MODELS[:-1]} == before["uncertainty"]
        assert len(after["rows"]) * len(after["scenarios"]) == 40


def test_saved_chronos_controls_reuse_forecasts_and_bounds_and_outages_retain_targets():
    with ZipFile(ROOT / "release/demo-v1.zip") as archive:
        def evidence(scenario, suffix=""):
            return json.loads(archive.read(response_name(f"{BASE}/survival/{MODEL}/{scenario}{suffix}")))

        clean = evidence("clean")
        point_folds = clean["run"]["folds"]
        bands = evidence("clean", "/intervals")
        for scenario in SCENARIOS:
            result = evidence(scenario)
            intervals = evidence(scenario, "/intervals")
            assert result["cell"]["status"] == "ready"
            assert intervals["metrics"]["score_count"] == 672
            assert intervals["calibration_run_id"] == bands["calibration_run_id"]
            clean_mae = clean["cell"]["scores"]["mae_mw"]
            errors = []
            for clean_fold, fold, clean_band, band in zip(
                point_folds, result["run"]["folds"], bands["folds"], intervals["folds"], strict=True,
            ):
                assert (fold["issue_at"], fold["train_end_at"]) == (clean_fold["issue_at"], clean_fold["train_end_at"])
                for prior, current, prior_band, current_band in zip(
                    clean_fold["points"], fold["points"], clean_band["points"], band["points"], strict=True,
                ):
                    assert (current["target_at"], current["actual_mw"]) == (prior["target_at"], prior["actual_mw"])
                    if scenario.startswith("outcome_"):
                        assert current["forecast_mw"] == prior["forecast_mw"]
                        assert current_band["lower_mw"] == prior_band["lower_mw"]
                        assert current_band["upper_mw"] == prior_band["upper_mw"]
                    if scenario == "outage_none":
                        assert current["corrupted_forecast_mw"] == prior["forecast_mw"]
                        assert current_band["lower_mw"] == prior_band["lower_mw"]
                        assert current_band["upper_mw"] == prior_band["upper_mw"]
                    errors.append(current.get("corrupted_forecast_mw", current["forecast_mw"])
                                  - current.get("simulated_target_mw", current["actual_mw"]))
            assert fsum(map(abs, errors)) / 672 == result["cell"]["scores"]["mae_mw"]
            if scenario in ("outcome_0", "outage_none"):
                assert result["cell"]["scores"]["mae_mw"] == clean_mae
                assert intervals["metrics"] == bands["metrics"]
