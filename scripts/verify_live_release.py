"""Exercise a locally published combined Docker container without retaining uploads."""

import argparse
import gzip
import hashlib
import http.client
import json
import statistics
import subprocess
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener

from .check_custom_mode import examples


CUSTOM = "/api/v1/custom"
DEMO = "/api/v1/demo"
PRIVATE_MARKER = "private_csv_canary_73f52a"
READ_CGROUP = """
import json
from pathlib import Path
root = Path('/sys/fs/cgroup')
files = ('cpu.max', 'cpu.stat', 'memory.current', 'memory.peak', 'memory.max', 'memory.swap.max', 'memory.events', 'pids.current', 'pids.max')
print(json.dumps({name: (root / name).read_text().strip() for name in files}))
"""
FIND_WORKER = """
import os, signal, sys
from pathlib import Path
for proc in Path('/proc').iterdir():
    if not proc.name.isdecimal():
        continue
    try:
        args = (proc / 'cmdline').read_bytes().split(b'\\0')
    except (FileNotFoundError, ProcessLookupError, PermissionError):
        continue
    if b'--multiprocessing-fork' in args and any(arg.startswith(b'from multiprocessing.spawn import spawn_main') for arg in args):
        if sys.argv[1] == 'kill':
            os.kill(int(proc.name), signal.SIGKILL)
        print(proc.name)
"""


class Verify:
    def __init__(self, origin, container):
        self.origin = origin
        self.container = container
        self.tokens = set()
        self.opener = build_opener(ProxyHandler({}))

    def request(self, path, method="GET", *, payload=None, token=None, origin=None, raw=None, use_gzip=False):
        headers = {"Accept-Encoding": "gzip"} if use_gzip else {}
        if raw is not None or payload is not None:
            headers["Content-Type"] = "application/json"
        if origin is not None:
            headers["Origin"] = origin
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        data = json.dumps(payload).encode() if payload is not None else raw
        request = Request(f"{self.origin}{path}", data=data, headers=headers, method=method)
        started = monotonic()
        try:
            response = self.opener.open(request, timeout=10)
        except HTTPError as error:
            response = error
        with response:
            content = response.read()
            if response.headers.get("Content-Encoding") == "gzip":
                content = gzip.decompress(content)
            return response.code, content, monotonic() - started, response.headers

    def packet(self, path, method="GET", *, expected=200, **kwargs):
        status, data, _, headers = self.request(path, method, **kwargs)
        assert status == expected, (path, method, status, data[:180])
        assert headers.get("Cache-Control") == "no-store"
        return json.loads(data)

    def admit(self, payload, expected=202):
        result = self.packet(f"{CUSTOM}/job", "POST", expected=expected, payload=payload, origin=self.origin)
        if expected == 202:
            self.tokens.add(result["token"])
            return result["token"]
        return result

    def wait(self, token, timeout=52):
        started = monotonic()
        while monotonic() - started < timeout:
            result = self.packet(f"{CUSTOM}/job", token=token, use_gzip=True)
            if result["status"] not in ("running", "cancelling"):
                return result
            sleep(0.2)
        raise AssertionError("Job remained active beyond its deadline")

    def discard(self, token):
        result = self.packet(f"{CUSTOM}/job", "DELETE", token=token, origin=self.origin)
        if result["status"] != "discarded":
            self.wait(token)
            assert self.packet(f"{CUSTOM}/job", "DELETE", token=token, origin=self.origin)["status"] == "discarded"

    def docker(self, *args):
        return subprocess.check_output(["docker", *args], text=True, encoding="utf-8", stderr=subprocess.STDOUT)

    def cgroup(self):
        return json.loads(self.docker("exec", self.container, "python", "-c", READ_CGROUP))

    def workers(self, action="inspect"):
        return self.docker("exec", self.container, "python", "-c", FIND_WORKER, action).splitlines()

    def slow_uploads(self):
        address = urlsplit(self.origin)
        connections = []
        try:
            for _ in range(2):
                connection = http.client.HTTPConnection(address.hostname, address.port, timeout=9)
                connections.append(connection)
                connection.putrequest("POST", f"{CUSTOM}/columns")
                connection.putheader("Content-Type", "application/json")
                connection.putheader("Content-Length", "100")
                connection.putheader("Origin", self.origin)
                connection.endheaders(b"{")
            until = monotonic() + 3
            while monotonic() < until:
                status, _, _, _ = self.request(f"{CUSTOM}/columns", "POST", payload={}, origin=self.origin)
                if status == 429:
                    break
                assert status == 422
                sleep(0.05)
            else:
                raise AssertionError("Both slow upload readers did not reserve the available ingress slots")
            assert self.packet("/api/health") == {"status": "ok"}
            for connection in connections:
                with connection.getresponse() as response:
                    assert response.status == 408
                    response.read()
            columns = self.packet(f"{CUSTOM}/columns", "POST", payload={"csv": "utc,target"}, origin=self.origin)
            assert columns == {"columns": ["utc", "target"]}
        finally:
            for connection in connections:
                connection.close()


def upload(name):
    csv, max_case = next((csv, size == 4096) for label, csv, size in examples() if label == name)
    csv = csv.replace("synthetic", PRIVATE_MARKER, 1)
    config = {"timestamp_column": "utc", "target_column": "measurement", "unit": "°C" if max_case else "packages",
              "season": 168 if max_case else 24, "horizon": 24 if max_case else 12, "step": 48 if max_case else 24,
              "calibration_folds": 12 if max_case else 10, "evaluation_folds": 8 if max_case else 4}
    return {"csv": csv, "config": config}


def without_runtimes(result):
    if isinstance(result, dict):
        return {key: without_runtimes(value) for key, value in result.items() if key not in {"audit", "evaluation_ms"}}
    if isinstance(result, list):
        return [without_runtimes(item) for item in result]
    return result


def usage(snapshot):
    return int(dict(line.split() for line in snapshot["cpu.stat"].splitlines())["usage_usec"])


def bench(verify, expect_timeout=False):
    statuses, latencies = [], []
    finished = Event()
    original_hash = hashlib.sha256(verify.request(f"{DEMO}/baseline")[1]).hexdigest()
    routes = (f"{DEMO}/baseline", f"{DEMO}/survival", f"{DEMO}/investigator")

    def demo_requests(index):
        count = 0
        while not finished.is_set():
            path = routes[index % len(routes)]
            status, _, seconds, _ = verify.request(path, use_gzip=True)
            statuses.append(status)
            latencies.append(seconds * 1_000)
            count += 1
            index += 1
            finished.wait(1.0 if expect_timeout else 0.45)
        return count

    before = verify.cgroup()
    started = monotonic()
    with ThreadPoolExecutor(max_workers=3) as pool:
        serving = [pool.submit(demo_requests, index) for index in range(3)]
        try:
            token = verify.admit(upload("temperature"))
            outcome = verify.wait(token)
            elapsed = monotonic() - started
        finally:
            finished.set()
        assert sum(task.result() for task in serving) == len(statuses) and len(statuses) >= 3
    after = verify.cgroup()
    assert statuses == [200] * len(statuses), statuses
    assert hashlib.sha256(verify.request(f"{DEMO}/baseline")[1]).hexdigest() == original_hash
    assert not verify.workers()
    print(json.dumps({"limits": before["cpu.max"] + " / " + before["memory.max"], "job_status": outcome["status"],
                      "job_seconds": round(elapsed, 2), "container_cpu_seconds": round((usage(after) - usage(before)) / 1e6, 3),
                      "container_peak_mib": round(int(after["memory.peak"]) / (1024 ** 2), 2),
                      "memory_before_mib": round(int(before["memory.current"]) / (1024 ** 2), 2),
                      "memory_after_mib": round(int(after["memory.current"]) / (1024 ** 2), 2),
                      "demo_requests": len(statuses), "demo_median_ms": round(statistics.median(latencies), 1),
                      "demo_p95_ms": round(statistics.quantiles(latencies, n=20, method="inclusive")[-1], 1),
                      "memory_events": after["memory.events"].replace("\n", ", "), "frozen_baseline_sha256": original_hash}), flush=True)
    assert outcome["status"] == ("timed_out" if expect_timeout else "ready"), outcome.get("message")
    assert dict(line.split() for line in after["memory.events"].splitlines())["oom_kill"] == "0"
    verify.discard(token)
    if not expect_timeout:
        result = outcome["result"]
        assert result["rows"] == 4096 and result["config"]["unit"] == "°C"
        assert all(cell["status"] == "ready" for cell in result["cells"] if not cell["scenario"].startswith("outcome"))
        assert all("positive scoring targets" in cell["reason"] for cell in result["cells"] if cell["scenario"].startswith("outcome"))


def exercises(verify):
    columns = f"{CUSTOM}/columns"
    job = f"{CUSTOM}/job"
    payload = upload("warehouse")
    verify.packet(columns, "POST", expected=403, payload={"csv": payload["csv"]}, origin="https://other.example")
    verify.packet(columns, "POST", expected=413, raw=b"x" * 786_433, origin=verify.origin)
    verify.packet(columns, "POST", expected=422, payload={"csv": '"unbalanced'}, origin=verify.origin)
    verify.slow_uploads()

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(lambda _: verify.request(job, "POST", payload=upload("temperature"), origin=verify.origin), range(6)))
    assert sorted(status for status, *_ in results) == [202, 429, 429, 429, 429, 429]
    token = next(json.loads(raw)["token"] for status, raw, *_ in results if status == 202)
    verify.tokens.add(token)
    verify.packet(job, expected=404, token="x" * 43)
    assert verify.packet(job, "DELETE", token=token, origin=verify.origin)["status"] == "cancelling"
    assert verify.wait(token)["status"] == "cancelled" and not verify.workers()
    verify.discard(token)

    token = verify.admit(upload("temperature"))
    assert len(verify.workers("kill")) == 1
    assert verify.wait(token)["code"] == "WORKER_EXIT" and not verify.workers()
    verify.discard(token)

    invalid = {**payload, "csv": f"utc,measurement\n2024-01-01T00:00Z,{PRIVATE_MARKER}"}
    for _ in range(4):
        token = verify.admit(invalid)
        result = verify.wait(token)
        assert result["code"] == "INVALID_DATA" and PRIVATE_MARKER not in result["message"]
    verify.admit(invalid, expected=429)
    for token in tuple(verify.tokens):
        status, *_ = verify.request(job, token=token)
        if status == 200:
            verify.discard(token)

    previous = None
    for _ in range(2):
        token = verify.admit(payload)
        result = verify.wait(token)["result"]
        assert result["config"]["unit"] == "packages" and all(cell["status"] == "ready" for cell in result["cells"])
        assert " MW" not in json.dumps(result["audit"])
        stable = without_runtimes(result)
        if previous is not None:
            assert stable == previous
        previous = stable
        verify.discard(token)
        assert not verify.workers()
    logs = verify.docker("logs", verify.container)
    assert PRIVATE_MARKER not in logs and all(token not in logs for token in verify.tokens)
    counts = verify.cgroup()
    print("Repeated uploads, two slow bodies, payload rejection, six simultaneous submissions, cancellation, abrupt worker exit, bounded result slots, unit labels, and privacy checks passed.", flush=True)
    print(json.dumps({"after_exercises_memory_mib": round(int(counts["memory.current"]) / (1024 ** 2), 2),
                      "peak_mib": round(int(counts["memory.peak"]) / (1024 ** 2), 2),
                      "pids_remaining_including_probe": int(counts["pids.current"]),
                      "memory_events": counts["memory.events"].replace("\n", ", ")}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", default="http://127.0.0.1:8080")
    parser.add_argument("--container", required=True)
    parser.add_argument("--image", default="ghostforecast-live:local")
    parser.add_argument("--expect-timeout", action="store_true")
    args = parser.parse_args()
    origin = urlsplit(args.origin)
    if (origin.scheme != "http" or origin.hostname not in ("127.0.0.1", "localhost") or origin.port is None
            or args.origin != f"http://{origin.hostname}:{origin.port}"):
        parser.error("Use a local HTTP origin with an explicit port.")
    verify = Verify(args.origin, args.container)
    flags = verify.docker("inspect", "--format", "{{.Config.Image}} {{.HostConfig.ReadonlyRootfs}}", args.container).strip()
    assert flags == f"{args.image} true", "Run this verifier against the read-only local live profile."
    assert json.loads(verify.docker("inspect", "--format", "{{json .Mounts}}", args.container)) == []
    original_filesystem = verify.docker("diff", verify.container)
    assert set(original_filesystem.splitlines()) <= {"C /usr", "C /usr/sbin", "A /usr/sbin/docker-init"}
    assert verify.packet("/api/health") == {"status": "ok"}
    bench(verify, args.expect_timeout)
    if not args.expect_timeout:
        exercises(verify)
    assert verify.docker("diff", verify.container) == original_filesystem, "The runtime filesystem changed during verification."
    print("No writable mounts or workload filesystem changes.", flush=True)


if __name__ == "__main__":
    main()
