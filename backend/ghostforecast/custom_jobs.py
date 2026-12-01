"""Single-process coordinator for isolated, short-lived custom analysis workers."""

import multiprocessing
import secrets
from dataclasses import dataclass, field
from multiprocessing.connection import Connection
from threading import Lock, Thread, Timer
from time import monotonic

from .custom_analysis import analyze, analyze_exploration
from .custom_input import CustomConfig, InputError


JOB_TIMEOUT = 45.0
RESULT_TTL = 300.0
RESULT_SLOTS = 4


def run_worker(sender: Connection, csv: str, config: CustomConfig, exploration: tuple[dict, dict] | None = None) -> None:
    with sender:
        try:
            def progress(stage, completed, total):
                sender.send(("running", {"stage": stage, "completed": completed, "total": total}))

            result = analyze_exploration(csv, config, progress, *exploration) if exploration else analyze(csv, config, progress)
            sender.send(("ready", {"result": result}))
        except InputError as error:
            sender.send(("failed", {"message": str(error), "code": "INVALID_DATA"}))
        except Exception:
            sender.send(("failed", {"message": "The analysis worker could not finish. Try a smaller configuration.",
                                    "code": "WORKER_FAILED"}))


class CapacityError(RuntimeError):
    pass


@dataclass
class Job:
    snapshot: dict = field(default_factory=lambda: {"status": "running", "stage": "Validating CSV", "completed": 0, "total": 0})
    finished_at: float | None = None
    stopped: str | None = None


class CustomJobs:
    def __init__(self, *, timeout: float = JOB_TIMEOUT, ttl: float = RESULT_TTL, worker=run_worker) -> None:
        self.timeout = timeout
        self.ttl = ttl
        self.worker = worker
        self.context = multiprocessing.get_context("spawn")
        self.lock = Lock()
        self.jobs: dict[str, Job] = {}
        self.active = None

    def _expire(self) -> None:
        now = monotonic()
        for token, job in tuple(self.jobs.items()):
            if job.finished_at is not None and now - job.finished_at >= self.ttl:
                del self.jobs[token]

    def expire(self) -> None:
        with self.lock:
            self._expire()

    def start(self, csv: str | None, config: CustomConfig, *, exploration: tuple[dict, dict] | None = None) -> str:
        with self.lock:
            self._expire()
            if self.active is not None:
                raise CapacityError("Another analysis is running. Wait for it to finish and retry.")
            if len(self.jobs) >= RESULT_SLOTS:
                raise CapacityError("The temporary result slots are full. Clear a finished result or wait for it to expire.")
            token = secrets.token_urlsafe(32)
            reader, sender = self.context.Pipe(duplex=False)
            args = (sender, csv, config, exploration) if exploration else (sender, csv, config)
            process = self.context.Process(target=self.worker, args=args, daemon=True)
            try:
                process.start()
            except Exception:
                reader.close()
                raise
            finally:
                sender.close()
            self.jobs[token] = Job()
            monitor = Thread(target=self._monitor, args=(token, process, reader), daemon=True)
            self.active = (token, process, monitor)
            monitor.start()
            return token

    def get(self, token: str) -> dict | None:
        with self.lock:
            self._expire()
            job = self.jobs.get(token)
            return dict(job.snapshot) if job else None

    def discard(self, token: str) -> dict | None:
        with self.lock:
            self._expire()
            job = self.jobs.get(token)
            if job is None:
                return None
            if job.finished_at is not None:
                del self.jobs[token]
                return {"status": "discarded"}
            self._stop(token, "cancelled")
            return dict(job.snapshot)

    def _stop(self, token: str, reason: str) -> None:
        if self.active is None or self.active[0] != token:
            return
        job = self.jobs[token]
        if job.stopped is None:
            job.stopped = reason
            job.snapshot = {"status": "cancelling", "stage": "Stopping worker"}
            if self.active[1].is_alive():
                self.active[1].terminate()

    def _timeout(self, token: str) -> None:
        with self.lock:
            self._stop(token, "timed_out")

    def _monitor(self, token: str, process, reader: Connection) -> None:
        deadline = Timer(self.timeout, self._timeout, (token,))
        deadline.daemon = True
        deadline.start()
        terminal = {"status": "failed", "message": "The worker stopped before producing a result. Try a smaller analysis.",
                    "code": "WORKER_EXIT"}
        try:
            with reader:
                while True:
                    if not reader.poll(0.10):
                        if not process.is_alive() and not reader.poll(0):
                            break
                        continue
                    status, payload = reader.recv()
                    if status != "running":
                        terminal = {"status": status, **payload}
                        break
                    with self.lock:
                        if self.jobs[token].stopped is None:
                            self.jobs[token].snapshot = {"status": status, **payload}
        except (EOFError, OSError):
            pass
        finally:
            process.join(timeout=0.5)
            if process.is_alive():
                process.kill()
                process.join()
            deadline.cancel()
            with self.lock:
                job = self.jobs[token]
                if job.stopped == "timed_out":
                    terminal = {"status": "timed_out", "message": f"The analysis reached its {self.timeout:g}-second limit. Try fewer folds or a shorter horizon."}
                elif job.stopped == "cancelled":
                    terminal = {"status": "cancelled", "message": "Analysis cancelled. The upload has been discarded."}
                job.snapshot = terminal
                job.finished_at = monotonic()
                self.active = None
                process.close()

    def close(self) -> None:
        with self.lock:
            monitor = None
            if self.active is not None:
                token, _, monitor = self.active
                self._stop(token, "cancelled")
        if monitor is not None:
            monitor.join()
        with self.lock:
            self.jobs.clear()
