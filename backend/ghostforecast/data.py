import csv
import hashlib
import io
import json
import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

DATASET_ID = "electricity_isne_hourly_v1"
DEMO_DIRECTORY = Path(__file__).resolve().parents[2] / "data" / "demo"
HOUR = timedelta(hours=1)


class DemoDataError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class DatasetMetadata:
    id: str
    sha256: str
    source_url: str
    retrieved_at: date
    unit: str


@dataclass(frozen=True)
class Observation:
    timestamp: datetime
    demand_mw: float


@dataclass(frozen=True)
class DemoDataset:
    metadata: DatasetMetadata
    observations: tuple[Observation, ...]


def parse_utc(value: str) -> datetime:
    if not value.endswith("Z"):
        raise ValueError("Expected an ISO 8601 UTC timestamp ending in Z")
    return datetime.fromisoformat(value)


def load_demo_dataset(directory: Path | None = None) -> DemoDataset:
    directory = directory if directory is not None else DEMO_DIRECTORY
    try:
        content = (directory / f"{DATASET_ID}.csv").read_bytes()
    except FileNotFoundError as error:
        raise DemoDataError(
            "DEMO_DATA_MISSING", "Prepare the electricity demo file, then retry."
        ) from error
    except OSError as error:
        raise DemoDataError(
            "DEMO_DATA_INVALID", "The local electricity demo file could not be read."
        ) from error

    try:
        manifest = json.loads((directory / f"{DATASET_ID}.json").read_text(encoding="utf-8"))
        source = manifest["source"]
        fixture = manifest["fixture"]
        digest = hashlib.sha256(content).hexdigest()
        if digest != fixture["sha256"]:
            raise ValueError("Fixture checksum does not match provenance")
        if (
            manifest["dataset_id"] != DATASET_ID
            or fixture["unit"] != "MW"
            or fixture["frequency_hours"] != 1
        ):
            raise ValueError("Unexpected electricity series, unit, or frequency")

        start = parse_utc(fixture["first_hour_ending_utc"])
        end = parse_utc(fixture["last_hour_ending_utc"])
        reader = csv.reader(io.StringIO(content.decode("utf-8")))
        if next(reader, None) != ["timestamp_utc", "demand_mw"]:
            raise ValueError("Unexpected prepared electricity columns")

        observations: list[Observation] = []
        expected_time = start
        for raw_timestamp, raw_demand in reader:
            timestamp = parse_utc(raw_timestamp)
            demand = float(raw_demand)
            if timestamp != expected_time or not math.isfinite(demand) or demand <= 0:
                raise ValueError("Invalid demand or non-contiguous UTC hour")
            observations.append(Observation(timestamp, demand))
            expected_time += HOUR

        if (
            not observations
            or len(observations) != fixture["row_count"]
            or observations[-1].timestamp != end
        ):
            raise ValueError("Fixture row count or hourly bounds do not match provenance")

        metadata = DatasetMetadata(
            id=manifest["dataset_id"],
            sha256=digest,
            source_url=source["url"],
            retrieved_at=date.fromisoformat(source["retrieved_at"]),
            unit=fixture["unit"],
        )
    except (OSError, ValueError, KeyError, TypeError, AttributeError, csv.Error) as error:
        raise DemoDataError(
            "DEMO_DATA_INVALID", "Verify or rebuild the pinned electricity demo file, then retry."
        ) from error

    return DemoDataset(metadata, tuple(observations))
