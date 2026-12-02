"""Package the verified local benchmark for the read-only public demo."""

import argparse
import json
from dataclasses import replace
from importlib.metadata import version
from pathlib import Path
from tempfile import NamedTemporaryFile

from pydantic import TypeAdapter

from deployment.bundle import (
    DATASET_ID, FIXTURE, MANIFEST, MODELS, OUTAGES, PROTOCOLS, PROVENANCE, SCENARIOS, SCHEMA_VERSION,
    SEVERITIES, BundleError, json_bytes, record_name, response_name, sha256,
    validate_content, validate_manifest, write_zip,
)
from ghostforecast import calibration, evaluation, outages, scenarios
from ghostforecast.chronos_model import DEPENDENCIES as CHRONOS_DEPENDENCIES, SETTINGS as CHRONOS_SETTINGS
from ghostforecast.comparison import DemoModelResults, score_shock
from ghostforecast.data import DEMO_DIRECTORY, DemoDataError, load_demo_dataset
from ghostforecast.models import ModelId
from ghostforecast.survival import SCENARIO_BY_ID, build_survival_matrix, survival_evidence, survival_intervals
from ghostforecast.vulnerability import (
    DEFAULT_INCLUDE_INTERVALS, DEFAULT_MODEL_IDS, DEFAULT_SEVERITY_GRID, DEFAULT_WINDOW_GRID,
)

RUNTIME_BASE = "/api/v1/demo"
ROOT = Path(__file__).resolve().parents[1]


def build_payloads(dataset_dir: Path, artifact_dir: Path) -> dict[str, bytes]:
    dataset = load_demo_dataset(dataset_dir)
    provenance = (dataset_dir / f"{DATASET_ID}.json").read_bytes()
    actual = {
        "dataset_preparation": json.loads(provenance)["preparation_version"],
        "point_schema": evaluation.SCHEMA_VERSION,
        "point_evaluation": evaluation.METHOD_VERSION,
        "outcome_shock_schema": scenarios.SCHEMA_VERSION,
        "outcome_shock": scenarios.SCENARIO_VERSION,
        "outage_schema": outages.SCHEMA_VERSION,
        "historical_outage": {config.version for config in outages.OUTAGE_CONFIGS.values()},
        "conformal": calibration.PROTOCOL_VERSION,
    }
    expected = {**PROTOCOLS, "historical_outage": {PROTOCOLS["historical_outage"]}}
    if (
        actual != expected or tuple(ModelId) != MODELS or tuple(SCENARIO_BY_ID) != SCENARIOS
        or tuple(str(item.value) for item in scenarios.OutcomeShockSeverity) != SEVERITIES
        or tuple(outages.InputOutagePreset) != OUTAGES
    ):
        raise BundleError("The source benchmark protocols differ from the release contract.")

    store = DemoModelResults(artifact_dir)
    calibrations = calibration.CalibrationResults(artifact_dir)
    payloads = {FIXTURE: (dataset_dir / f"{DATASET_ID}.csv").read_bytes(), PROVENANCE: provenance}
    records = {}

    def keep_record(key, identity, artifact_name):
        records[key] = identity
        payloads[record_name(key.split("/")[0], identity)] = (artifact_dir / artifact_name).read_bytes()

    def save_response(path, value, query=""):
        payloads[response_name(f"{RUNTIME_BASE}{path}", query)] = TypeAdapter(type(value)).dump_json(value)

    for model in ModelId:
        clean = store.cached_model(dataset, model)
        if clean is None or clean.run is None:
            raise BundleError(f"Prepare the verified clean artifact for {model}.")
        clean_id = clean.run.run_id
        keep_record(f"clean/{model}", clean_id, f"{clean_id}.json")
        calibrated = calibrations.cached(dataset, model)
        if calibrated is None or calibrated.profile is None:
            raise BundleError(f"Prepare the verified calibration artifact for {model}.")
        calibration_id = calibrated.profile.run_id
        keep_record(f"calibration/{model}", calibration_id, f"calibration-{calibration_id}.json")

        prefix = f"/models/{model}"
        save_response(prefix, clean)
        if model == ModelId.SEASONAL_NAIVE:
            save_response("/baseline", clean.run)
        for severity in scenarios.OutcomeShockSeverity:
            shock = score_shock(clean, severity)
            query = f"severity_percent={severity.value}"
            # Shock scoring happens at packaging time. Fit timings from saved runs stay intact.
            save_response(f"{prefix}/outcome-shock", replace(shock, scoring_ms=None), query)
            if model == ModelId.SEASONAL_NAIVE:
                save_response("/outcome-shock", shock.outcome, query)
        for preset in outages.InputOutagePreset:
            outage = store.cached_outage(dataset, model, clean.run, preset)
            if outage is None or outage.outcome is None:
                raise BundleError(f"Prepare the verified {preset} artifact for {model}.")
            outage_id = outage.outcome.run_id
            keep_record(f"outage/{model}/{preset}", outage_id, f"outage-{outage_id}.json")
            save_response(f"{prefix}/historical-outage", outage, f"preset={preset}")

        for scenario in SCENARIO_BY_ID.values():
            path = f"/survival/{model}/{scenario.id}"
            evidence = survival_evidence(dataset, store, model, scenario)
            bands = survival_intervals(dataset, store, calibrations, model, scenario)
            if evidence.run is None or bands.metrics is None:
                raise BundleError(f"Missing computed evidence for {model} under {scenario.id}.")
            if scenario.family == "outcome_shock":
                evidence = replace(evidence, cell=replace(evidence.cell, scoring_ms=None))
            save_response(path, evidence)
            save_response(f"{path}/intervals", replace(bands, scoring_ms=None))

    matrix = build_survival_matrix(dataset, store, calibrations)
    rows = tuple(replace(row, cells=tuple(
        replace(cell, scoring_ms=None) if SCENARIO_BY_ID[cell.scenario_id].family == "outcome_shock" else cell
        for cell in row.cells
    )) for row in matrix.rows)
    uncertainty = {
        model: {key: replace(result, scoring_ms=None) for key, result in values.items()}
        for model, values in matrix.uncertainty.items()
    }
    save_response("/survival", replace(matrix, rows=rows, uncertainty=uncertainty))

    # Vulnerability search defaults (GET endpoint, served as a static response).
    defaults_payload = {
        "severity_grid": list(DEFAULT_SEVERITY_GRID),
        "window_grid": [(w[0], w[1]) for w in DEFAULT_WINDOW_GRID],
        "default_model_ids": [mid.value for mid in DEFAULT_MODEL_IDS],
        "include_intervals": DEFAULT_INCLUDE_INTERVALS,
    }
    payloads[response_name(f"{RUNTIME_BASE}/vulnerability-search/defaults")] = json.dumps(defaults_payload).encode()

    manifest = {
        "schema_version": SCHEMA_VERSION,
        "protocols": PROTOCOLS,
        "dataset_sha256": dataset.metadata.sha256,
        "chronos": {**dict(CHRONOS_SETTINGS), "inference_dependencies": CHRONOS_DEPENDENCIES},
        "training_dependencies": {
            package: version(package) for package in ("statsforecast", "lightgbm", "numpy", "scipy", "coreforecast")
        },
        "records": records,
        "files": {name: {"bytes": len(data), "sha256": sha256(data)} for name, data in payloads.items()},
    }
    validate_manifest(manifest)
    validate_content(manifest, payloads.__getitem__)
    payloads[MANIFEST] = json_bytes(manifest)
    return payloads


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "release/demo-v1.zip")
    parser.add_argument("--dataset-dir", type=Path, default=DEMO_DIRECTORY)
    parser.add_argument("--artifact-dir", type=Path, default=ROOT / "artifacts/model-runs-v1")
    args = parser.parse_args()
    try:
        payloads = build_payloads(args.dataset_dir, args.artifact_dir)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=args.output.parent, suffix=".tmp", delete=False) as temporary:
            stage = Path(temporary.name)
        try:
            write_zip(stage, payloads)
            stage.replace(args.output)
        finally:
            stage.unlink(missing_ok=True)
        digest = sha256(args.output.read_bytes())
        args.output.with_suffix(".sha256").write_text(f"{digest}\n", encoding="ascii", newline="\n")
    except (OSError, ValueError, DemoDataError) as error:
        parser.exit(1, f"Release preparation failed: {error}\n")
    print(f"{args.output} ({args.output.stat().st_size:,} bytes)\nSHA-256 {digest}")


if __name__ == "__main__":
    main()
