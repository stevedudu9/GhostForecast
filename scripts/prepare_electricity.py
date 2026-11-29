"""Prepare and verify the pinned, credential-free EIA-930 demo fixture."""

import argparse
import csv
import hashlib
import io
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tempfile import NamedTemporaryFile

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = PROJECT_ROOT / "data/demo/electricity_isne_hourly_v1.json"


def prepare_csv(source_path: Path, manifest: dict) -> bytes:
    source = manifest["source"]
    fixture = manifest["fixture"]
    columns = source["columns"]
    start = datetime.fromisoformat(fixture["first_hour_ending_utc"])
    end = datetime.fromisoformat(fixture["last_hour_ending_utc"])
    observations: dict[datetime, Decimal] = {}

    with source_path.open(encoding="utf-8-sig", newline="") as source_file:
        reader = csv.DictReader(source_file)
        missing_columns = set(columns.values()) - set(reader.fieldnames or [])
        if missing_columns:
            raise ValueError(f"Missing EIA columns: {', '.join(sorted(missing_columns))}")

        for row in reader:
            if row[columns["series"]] != source["balancing_authority"]:
                continue

            timestamp = datetime.strptime(
                row[columns["timestamp_utc"]], "%m/%d/%Y %I:%M:%S %p"
            ).replace(tzinfo=timezone.utc)
            if not start <= timestamp <= end:
                continue
            if timestamp in observations:
                raise ValueError(f"Duplicate hour ending at {timestamp.isoformat()}")

            demand_text = row[columns["demand_mw"]]
            if demand_text is None or not demand_text.strip():
                raise ValueError(f"Missing demand at {timestamp.isoformat()}")
            try:
                demand = Decimal(demand_text)
            except InvalidOperation as error:
                raise ValueError(f"Invalid demand at {timestamp.isoformat()}") from error
            if not demand.is_finite() or demand <= 0:
                raise ValueError(f"Demand must be positive and finite at {timestamp.isoformat()}")
            observations[timestamp] = demand

    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["timestamp_utc", "demand_mw"])

    hour = timedelta(hours=1)
    expected = [start + index * hour for index in range(fixture["row_count"])]
    if expected[-1] != end:
        raise ValueError("Manifest bounds and hourly row count disagree")
    for timestamp in expected:
        if timestamp not in observations:
            raise ValueError(f"Missing observation for {timestamp.isoformat()}")
        writer.writerow(
            [timestamp.strftime("%Y-%m-%dT%H:%M:%SZ"), format(observations[timestamp], "f")]
        )
    if len(observations) != len(expected):
        raise ValueError("Unexpected off-grid timestamps in the EIA source interval")

    return output.getvalue().encode("utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify the existing fixture.")
    args = parser.parse_args()

    try:
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        source_path = PROJECT_ROOT / manifest["source"]["path"]
        fixture_path = PROJECT_ROOT / manifest["fixture"]["path"]
        with source_path.open("rb") as source_file:
            source_hash = hashlib.file_digest(source_file, "sha256").hexdigest()
        if source_hash != manifest["source"]["sha256"]:
            raise ValueError("EIA download differs from the pinned revision")

        prepared_csv = prepare_csv(source_path, manifest)
        prepared_hash = hashlib.sha256(prepared_csv).hexdigest()
        if prepared_hash != manifest["fixture"]["sha256"]:
            raise ValueError("Prepared CSV differs from the pinned fixture")

        if args.check:
            if fixture_path.read_bytes() != prepared_csv:
                raise ValueError("Local fixture differs from the pinned fixture")
        else:
            with NamedTemporaryFile(dir=fixture_path.parent, suffix=".tmp", delete=False) as file:
                temporary_path = Path(file.name)
                file.write(prepared_csv)
            try:
                temporary_path.replace(fixture_path)
            finally:
                temporary_path.unlink(missing_ok=True)
    except (OSError, ValueError) as error:
        parser.exit(1, f"EIA fixture validation failed: {error}\n")

    row_count = manifest["fixture"]["row_count"]
    print(f"Verified {row_count:,} hourly observations; SHA-256 {prepared_hash}")


if __name__ == "__main__":
    main()
