"""Validation and chronological scheduling for the local custom-data service."""

import csv
import hashlib
import io
import re
from dataclasses import dataclass, fields
from datetime import UTC, datetime, timedelta
from math import isfinite


MAX_CSV_BYTES = 393_216
MAX_BODY_BYTES = 786_432
MAX_ROWS = 4_096
MAX_COLUMNS = 32
MAX_VALUE = 1e12
MIN_HISTORY = 336
HOUR = timedelta(hours=1)
TIMESTAMP = re.compile(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d(?:\.\d{1,6})?)?(?:Z|[+-]\d\d:\d\d)\Z", re.ASCII)
NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z")
CONFIG_LIMITS = {"season": (2, 168), "horizon": (1, 24), "step": (1, 48),
                 "calibration_folds": (9, 12), "evaluation_folds": (2, 8)}


class InputError(ValueError):
    pass


@dataclass(frozen=True)
class CustomConfig:
    timestamp_column: str
    target_column: str
    unit: str
    season: int
    horizon: int
    step: int
    calibration_folds: int
    evaluation_folds: int


@dataclass(frozen=True)
class Series:
    timestamps: tuple[datetime, ...]
    values: tuple[float, ...]
    sha256: str


def validated_config(data: object) -> CustomConfig:
    if type(data) is not dict or set(data) != {field.name for field in fields(CustomConfig)}:
        raise InputError("Choose the timestamp, target, unit and all rolling evaluation settings.")
    for name, (minimum, maximum) in CONFIG_LIMITS.items():
        if type(data[name]) is not int or not minimum <= data[name] <= maximum:
            raise InputError(f"{name.replace('_', ' ').capitalize()} must be a whole number from {minimum} to {maximum}.")
    for name, limit in (("timestamp_column", 80), ("target_column", 80), ("unit", 24)):
        value = data[name]
        if type(value) is not str or not value.strip() or len(value) > limit or not value.isprintable():
            raise InputError(f"Enter a valid {name.replace('_', ' ')} of at most {limit} characters.")
    if data["timestamp_column"] == data["target_column"]:
        raise InputError("Timestamp and target must use different columns.")
    if data["step"] < data["horizon"]:
        raise InputError("Origin spacing must be at least the horizon so evaluation targets do not overlap.")
    return CustomConfig(**{**data, "unit": data["unit"].strip()})


def csv_text(value: object) -> str:
    if type(value) is not str or not value or "\x00" in value:
        raise InputError("Choose a nonempty UTF-8 CSV file.")
    try:
        if len(value.encode("utf-8")) > MAX_CSV_BYTES:
            raise InputError("The CSV exceeds the 384 KiB file limit.")
    except UnicodeError as error:
        raise InputError("Use UTF-8 text in the CSV.") from error
    return value


def open_csv(value: str) -> tuple[list[str], csv.reader]:
    reader = csv.reader(io.StringIO(value.removeprefix("\ufeff"), newline=""), strict=True)
    try:
        columns = [name.strip() for name in next(reader, [])]
    except csv.Error as error:
        raise InputError("The CSV header is malformed. Use comma-separated fields and balanced quotes.") from error
    if (not 2 <= len(columns) <= MAX_COLUMNS or len(set(columns)) != len(columns)
            or any(not name or len(name) > 80 or not name.isprintable() for name in columns)):
        raise InputError("The CSV needs 2 to 32 unique, nonempty column names, each at most 80 characters.")
    return columns, reader


def parse_series(value: str, config: CustomConfig) -> Series:
    columns, reader = open_csv(value)
    if config.timestamp_column not in columns or config.target_column not in columns:
        raise InputError("The selected columns must be present in the CSV header.")
    time_index, value_index = (columns.index(name) for name in (config.timestamp_column, config.target_column))
    timestamps, values, seen = [], [], set()
    try:
        for row_index, row in enumerate(reader, 2):
            if row_index > MAX_ROWS + 1:
                raise InputError(f"The CSV exceeds {MAX_ROWS:,} observations.")
            if not row:
                raise InputError(f"CSV row {row_index} is blank. Remove blank records and supply every hourly observation.")
            if len(row) != len(columns):
                raise InputError(f"CSV row {row_index} has a different number of fields from the header.")
            when = row[time_index].strip()
            if not TIMESTAMP.fullmatch(when):
                raise InputError(f"CSV row {row_index} needs an ISO 8601 timestamp with Z or a UTC offset.")
            try:
                timestamp = datetime.fromisoformat(when).astimezone(UTC)
            except (ValueError, OverflowError) as error:
                raise InputError(f"CSV row {row_index} has an invalid timestamp.") from error
            if timestamp.minute or timestamp.second or timestamp.microsecond:
                raise InputError(f"CSV row {row_index} is off the hourly UTC grid. Only hourly data are supported.")
            if timestamp in seen:
                raise InputError(f"CSV row {row_index} duplicates an earlier UTC timestamp.")
            if timestamps and timestamp < timestamps[-1]:
                raise InputError(f"CSV row {row_index} is out of order. Sort timestamps from oldest to newest.")
            if timestamps and timestamp - timestamps[-1] != HOUR:
                raise InputError(f"CSV row {row_index} follows a gap or a non-hourly frequency. Supply continuous hourly data.")
            raw = row[value_index].strip()
            if len(raw) > 64 or not NUMBER.fullmatch(raw):
                raise InputError(f"CSV row {row_index} needs a numeric, finite target. Fill missing observations at the source.")
            target = float(raw)
            if not isfinite(target) or abs(target) > MAX_VALUE:
                raise InputError(f"CSV row {row_index} needs a finite target within ±1 trillion units.")
            timestamps.append(timestamp)
            values.append(target)
            seen.add(timestamp)
    except csv.Error as error:
        raise InputError(f"Malformed or oversized CSV field near line {reader.line_num}.") from error
    if not values:
        raise InputError("The CSV contains a header but no observations.")
    return Series(tuple(timestamps), tuple(values), hashlib.sha256(value.encode("utf-8")).hexdigest())


def schedule(length: int, config: CustomConfig) -> tuple[tuple[int, ...], tuple[int, ...]]:
    last_issue = length - 1 - config.horizon
    first_final = last_issue - (config.evaluation_folds - 1) * config.step
    last_calibration = first_final - max(config.step, config.horizon + 2)
    first_calibration = last_calibration - (config.calibration_folds - 1) * config.step
    required_history = max(MIN_HISTORY, 2 * config.season)
    if first_calibration < required_history:
        minimum = length + required_history - first_calibration
        raise InputError(f"These settings require at least {minimum:,} hourly observations. The CSV has {length:,}.")
    return (tuple(range(first_calibration, last_calibration + 1, config.step)),
            tuple(range(first_final, last_issue + 1, config.step)))
