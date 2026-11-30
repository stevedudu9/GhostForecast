"""Generate synthetic verification CSVs or exercise the loopback custom API."""

import argparse
import json
from datetime import UTC, datetime, timedelta
from math import sin, tau
from pathlib import Path
from time import monotonic, sleep
from urllib.request import Request, urlopen


def examples():
    start = datetime(2024, 1, 1, tzinfo=UTC)
    for name, count in (("warehouse", 816), ("temperature", 4096)):
        rows = ["utc,measurement,unused_note"]
        for index in range(count):
            at = start + timedelta(hours=index)
            daily = sin(tau * (index % 24) / 24)
            weekly = sin(tau * (index % 168) / 168)
            value = (240 + 28 * daily + 11 * weekly + index / 150 + index % 13 if name == "warehouse"
                     else -12 + 7 * daily + 2 * weekly + index / 1000 + (index % 9) / 12)
            rows.append(f"{at.isoformat()},{value:.6f},synthetic")
        yield name, "\n".join(rows), count


def call(method, route, data=None, token=None):
    headers = {"Content-Type": "application/json"} if data is not None else {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(f"http://127.0.0.1:8001/api/v1/custom/{route}",
                      data=json.dumps(data).encode() if data is not None else None, headers=headers, method=method)
    with urlopen(request, timeout=8) as response:
        return json.load(response)


def resource(path):
    file = Path("/sys/fs/cgroup", path)
    return file.read_text().strip() if file.is_file() else None


def measure():
    print("Limits", {path: resource(path) for path in ("cpu.max", "memory.max", "pids.max")}, flush=True)
    for name, csv, count in examples():
        maximum = name == "temperature"
        config = {"timestamp_column": "utc", "target_column": "measurement", "unit": "°C" if maximum else "packages",
                  "season": 168 if maximum else 24, "horizon": 24 if maximum else 12, "step": 48 if maximum else 24,
                  "calibration_folds": 12 if maximum else 10, "evaluation_folds": 8 if maximum else 4}
        cpu_before = resource("cpu.stat")
        started = monotonic()
        token = call("POST", "job", {"csv": csv, "config": config})["token"]
        try:
            while monotonic() - started < 50:
                payload = call("GET", "job", token=token)
                if payload["status"] != "running":
                    break
                sleep(0.1)
            if payload["status"] != "ready":
                raise RuntimeError(payload)
            result = payload["result"]
            assert result["rows"] == count
            assert all(cell["status"] == "ready" for cell in result["cells"] if not cell["scenario"].startswith("outcome"))
            print(name, {"rows": count, "unit": config["unit"], "seconds": round(monotonic() - started, 2),
                         "cgroup_peak_bytes": resource("memory.peak"), "cpu_before": cpu_before, "cpu_after": resource("cpu.stat")}, flush=True)
            for cell in result["cells"]:
                if cell["status"] == "ready":
                    print(cell["model"], cell["scenario"], "MAE", round(cell["mae"], 4), "coverage",
                          round(cell["interval"]["coverage_percent"], 2), "Winkler",
                          round(cell["interval"]["mean_winkler"], 4), "fit ms", round(cell["evaluation_ms"], 1), flush=True)
                else:
                    print(cell["model"], cell["scenario"], cell["reason"], flush=True)
        finally:
            call("DELETE", "job", token=token)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path, help="Write synthetic CSVs for interactive browser verification")
    args = parser.parse_args()
    if args.fixtures:
        args.fixtures.mkdir(parents=True, exist_ok=True)
        for name, csv, _ in examples():
            (args.fixtures / f"{name}.csv").write_text(csv + "\n", encoding="utf-8")
        (args.fixtures / "invalid.csv").write_text("utc,measurement\n2024-01-01T00:00Z,nan\n", encoding="utf-8")
    else:
        measure()


if __name__ == "__main__":
    main()
