"""Read and verify the read-only demo bundle without forecasting dependencies."""

import argparse
import hashlib
import json
import re
from pathlib import Path
from zipfile import BadZipFile, ZipFile, ZipInfo, ZIP_DEFLATED

SCHEMA_VERSION = 2
PROTOCOLS = {
    "dataset_preparation": 1,
    "point_schema": 1,
    "point_evaluation": 1,
    "outcome_shock_schema": 1,
    "outcome_shock": 1,
    "outage_schema": 1,
    "historical_outage": 1,
    "conformal": 1,
}
DATASET_ID = "electricity_isne_hourly_v1"
FIXTURE = f"fixture/{DATASET_ID}.csv"
PROVENANCE = f"fixture/{DATASET_ID}.json"
MANIFEST = "manifest.json"
MODELS = ("seasonal_naive", "auto_ets", "auto_arima", "lightgbm", "chronos_bolt")
SEVERITIES = ("0", "10", "25")
OUTAGES = ("none", "recent_6h", "recent_24h", "weekly_reference_24h")
SCENARIOS = ("clean", *(f"outcome_{item}" for item in SEVERITIES), *(f"outage_{item}" for item in OUTAGES))
EXPECTED_SCORES = 672
EXPECTED_RESIDUALS = 720
MAX_MEMBER_BYTES = 2 * 1024 * 1024
MAX_TOTAL_BYTES = 24 * 1024 * 1024
SHA256 = re.compile(r"[a-f0-9]{64}")


class BundleError(ValueError):
    pass


def sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def response_name(path: str, query: str = "") -> str:
    key = path if not query else f"{path}?{query}"
    return f"responses/{sha256(key.encode())}.json"


def routes() -> dict[str, tuple[str, tuple[str, ...]] | None]:
    """Public paths and, where needed, the single legal query parameter and values."""
    base = "/api/v1/demo"
    paths = {
        f"{base}/baseline": None,
        f"{base}/outcome-shock": ("severity_percent", SEVERITIES),
        f"{base}/survival": None,
        f"{base}/vulnerability-search/defaults": None,
    }
    for model in MODELS:
        prefix = f"{base}/models/{model}"
        paths[prefix] = None
        paths[f"{prefix}/outcome-shock"] = ("severity_percent", SEVERITIES)
        paths[f"{prefix}/historical-outage"] = ("preset", OUTAGES)
        for scenario in SCENARIOS:
            detail = f"{base}/survival/{model}/{scenario}"
            paths[detail] = None
            paths[f"{detail}/intervals"] = None
    return paths


def response_names() -> set[str]:
    return {
        response_name(path, query)
        for path, constraint in routes().items()
        for query in ([f"{constraint[0]}={value}" for value in constraint[1]] if constraint else [""])
    }


def record_keys() -> set[str]:
    return {
        key for model in MODELS for key in (
            f"clean/{model}", f"calibration/{model}", *(f"outage/{model}/{preset}" for preset in OUTAGES),
        )
    }


def record_name(kind: str, identity: str) -> str:
    return f"records/{kind}-{identity}.json"


def json_bytes(value) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def parse_object(content: bytes, label: str) -> dict:
    try:
        value = json.loads(content)
    except (UnicodeError, json.JSONDecodeError) as error:
        raise BundleError(f"Invalid JSON in {label}.") from error
    if not isinstance(value, dict):
        raise BundleError(f"Invalid object in {label}.")
    return value


def validate_manifest(manifest: dict) -> set[str]:
    if manifest.get("schema_version") != SCHEMA_VERSION or manifest.get("protocols") != PROTOCOLS:
        raise BundleError("The bundle schema or benchmark protocol versions are incompatible.")
    records = manifest.get("records")
    files = manifest.get("files")
    dataset_sha = manifest.get("dataset_sha256")
    chronos = manifest.get("chronos")
    if (not isinstance(chronos, dict) or chronos.get("checkpoint") != "amazon/chronos-bolt-small"
            or not re.fullmatch(r"[a-f0-9]{40}", str(chronos.get("revision")))
            or any(not SHA256.fullmatch(str(chronos.get(key))) for key in ("weights_sha256", "config_sha256"))
            or chronos.get("context_hours") != 2048 or chronos.get("quantile") != "0.5"):
        raise BundleError("The bundle is missing the Chronos checkpoint provenance.")
    if (not isinstance(records, dict) or set(records) != record_keys() or not isinstance(files, dict)
            or not isinstance(dataset_sha, str) or not SHA256.fullmatch(dataset_sha)):
        raise BundleError("The bundle manifest is incomplete.")
    names = {FIXTURE, PROVENANCE, *response_names()}
    for key, identity in records.items():
        if not isinstance(identity, str) or not SHA256.fullmatch(identity):
            raise BundleError("A benchmark record identity is invalid.")
        names.add(record_name(key.split("/")[0], identity))
    if len(names) != 2 + len(response_names()) + len(records) or names != set(files):
        raise BundleError("Unexpected or missing bundle members.")
    total = 0
    for manifest_entry in files.values():
        if not isinstance(manifest_entry, dict):
            raise BundleError("Invalid file metadata.")
        size, digest = manifest_entry.get("bytes"), manifest_entry.get("sha256")
        if type(size) is not int or not 0 < size <= MAX_MEMBER_BYTES or not isinstance(digest, str) or not SHA256.fullmatch(digest):
            raise BundleError("A bundle member size or checksum is invalid.")
        total += size
    if total > MAX_TOTAL_BYTES:
        raise BundleError("The bundle is larger than the release limit.")
    return names


def validate_content(manifest: dict, read) -> None:
    """Check integrity and the immutable source record metadata."""
    for name, entry in manifest["files"].items():
        content = read(name)
        if len(content) != entry["bytes"] or sha256(content) != entry["sha256"]:
            raise BundleError(f"Checksum mismatch for {name}.")
    provenance = parse_object(read(PROVENANCE), PROVENANCE)
    if (
        provenance.get("dataset_id") != DATASET_ID
        or provenance.get("preparation_version") != PROTOCOLS["dataset_preparation"]
        or provenance.get("fixture", {}).get("sha256") != manifest["dataset_sha256"]
        or manifest["files"][FIXTURE]["sha256"] != manifest["dataset_sha256"]
    ):
        raise BundleError("The prepared fixture does not match its pinned provenance.")

    records = manifest["records"]
    for key, identity in records.items():
        kind, model, *variant = key.split("/")
        name = record_name(kind, identity)
        result = parse_object(read(name), name)
        execution = result.get("execution", {})
        expected = EXPECTED_RESIDUALS if kind == "calibration" else EXPECTED_SCORES
        if (
            execution.get("status") != "ready" or execution.get("model_id") != model
            or execution.get("dataset_sha256") != manifest["dataset_sha256"]
            or execution.get("score_count") != expected or execution.get("expected_score_count") != expected
        ):
            raise BundleError(f"Incomplete execution metadata for {key}.")
        run = result.get({"clean": "run", "calibration": "profile", "outage": "outcome"}[kind]) or {}
        if run.get("run_id") != identity:
            raise BundleError(f"Run identity mismatch for {key}.")
        if kind == "clean":
            valid = (
                run.get("schema_version") == PROTOCOLS["point_schema"]
                and run.get("dataset", {}).get("sha256") == manifest["dataset_sha256"]
                and run.get("summary", {}).get("score_count") == EXPECTED_SCORES
                and len(run.get("folds", ())) == 28
            )
        elif kind == "calibration":
            leads = run.get("leads", ())
            valid = (
                run.get("protocol_version") == PROTOCOLS["conformal"] and run.get("nominal_percent") == 90
                and run.get("residual_count") == EXPECTED_RESIDUALS and len(result.get("folds", ())) == 30
                and len(leads) == 24 and all(
                    lead.get("lead_hour") == index and lead.get("rank") == 28 and lead.get("residual_count") == 30
                    for index, lead in enumerate(leads, 1)
                )
            )
        else:
            config = run.get("config", {})
            valid = (
                run.get("schema_version") == PROTOCOLS["outage_schema"]
                and config.get("version") == PROTOCOLS["historical_outage"] and config.get("preset") == variant[0]
                and run.get("baseline_run_id") == records[f"clean/{model}"]
                and run.get("summary", {}).get("score_count") == EXPECTED_SCORES and len(run.get("folds", ())) == 28
            )
        if not valid:
            raise BundleError(f"Incompatible benchmark protocol or scope for {key}.")


def verify_directory(root: Path) -> dict:
    try:
        if root.is_symlink() or (root / MANIFEST).is_symlink():
            raise BundleError("Bundle files must be regular files.")
        manifest = parse_object((root / MANIFEST).read_bytes(), MANIFEST)
        names = validate_manifest(manifest)
        present = {entry.relative_to(root).as_posix() for entry in root.rglob("*") if not entry.is_dir()}
        if present != names | {MANIFEST} or any(entry.is_symlink() for entry in root.rglob("*")):
            raise BundleError("Unexpected, missing or linked files in the release directory.")

        def read(name):
            path = root / name
            if not path.is_file() or path.stat().st_size != manifest["files"][name]["bytes"]:
                raise BundleError(f"File size mismatch for {name}.")
            return path.read_bytes()

        validate_content(manifest, read)
        return manifest
    except (OSError, AttributeError, KeyError, TypeError) as error:
        raise BundleError("The bundle directory or manifest could not be verified.") from error


def unpack(archive: Path, destination: Path, expected_sha: str) -> None:
    """Verify a trusted release digest and exact entry set before extracting."""
    if not SHA256.fullmatch(expected_sha):
        raise BundleError("Set the expected release SHA-256 before unpacking.")
    try:
        if archive.stat().st_size > MAX_TOTAL_BYTES or sha256(archive.read_bytes()) != expected_sha:
            raise BundleError("The release archive SHA-256 does not match.")
        with ZipFile(archive) as zipped:
            manifest_entry = zipped.getinfo(MANIFEST)
            if manifest_entry.file_size > MAX_MEMBER_BYTES:
                raise BundleError("The release manifest is too large.")
            manifest = parse_object(zipped.read(MANIFEST), MANIFEST)
            names = validate_manifest(manifest) | {MANIFEST}
            entries = zipped.infolist()
            if len(entries) != len(names) or {entry.filename for entry in entries} != names:
                raise BundleError("Unexpected or duplicate ZIP entries.")
            if any(entry.file_size > MAX_MEMBER_BYTES for entry in entries):
                raise BundleError("A ZIP entry exceeds the release limit.")
            if any(zipped.getinfo(name).file_size != entry["bytes"] for name, entry in manifest["files"].items()):
                raise BundleError("A ZIP entry differs from its declared size.")
            validate_content(manifest, zipped.read)
            destination.mkdir(parents=True, exist_ok=False)
            for name in sorted(names):
                path = destination / name
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(zipped.read(name))
    except (BadZipFile, OSError, AttributeError, KeyError, TypeError) as error:
        raise BundleError("The release archive could not be verified or unpacked into a new directory.") from error


def write_zip(path: Path, payloads: dict[str, bytes]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(path, "w") as archive:
        for name, content in sorted(payloads.items()):
            entry = ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, content, compress_type=ZIP_DEFLATED, compresslevel=9)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("directory", type=Path)
    extract = commands.add_parser("unpack")
    extract.add_argument("archive", type=Path)
    extract.add_argument("directory", type=Path)
    extract.add_argument("--sha256", required=True)
    args = parser.parse_args()
    try:
        if args.command == "unpack":
            unpack(args.archive, args.directory, args.sha256)
        verified = verify_directory(args.directory)
    except BundleError as error:
        parser.exit(1, f"{error}\n")
    print(f"Verified {len(verified['records'])} benchmark and calibration records and {len(response_names())} API responses.")


if __name__ == "__main__":
    main()
