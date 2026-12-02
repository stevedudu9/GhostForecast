"""Generate verified Chronos artifacts locally and measure CPU inference resources."""

import argparse
import json
import os
from importlib.metadata import version
from pathlib import Path
from threading import Event, Thread
from time import perf_counter

from ghostforecast.calibration import CalibrationResults
from ghostforecast.chronos_model import MODEL_NAME, REVISION, load_pipeline
from ghostforecast.comparison import DemoModelResults
from ghostforecast.data import load_demo_dataset
from ghostforecast.model_ids import ModelId
from ghostforecast.outages import InputOutagePreset


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--profile", type=Path, required=True)
    args = parser.parse_args()

    import psutil

    process = psutil.Process()
    stage = "initialization"
    peaks = {}
    finished = Event()

    def sample():
        while not finished.is_set():
            current = stage
            rss = process.memory_info().rss
            peaks[current] = max(peaks.get(current, 0), rss)
            finished.wait(0.01)

    baseline_rss = process.memory_info().rss
    monitor = Thread(target=sample, daemon=True)
    monitor.start()
    measurements = {}
    try:
        directory = args.checkpoint.resolve()
        os.environ["GHOSTFORECAST_CHRONOS_MODEL_DIR"] = str(directory)
        start = perf_counter()
        load_pipeline(directory)
        measurements[stage] = {"wall_ms": (perf_counter() - start) * 1000}

        dataset = load_demo_dataset()
        calibrations = CalibrationResults()
        results = DemoModelResults()
        model = ModelId.CHRONOS_BOLT

        def measure(calculate, expected_field, folds, cached=None):
            before = process.cpu_times()
            start = perf_counter()
            result = cached if cached is not None else calculate()
            elapsed_ms = (perf_counter() - start) * 1000
            after = process.cpu_times()
            if getattr(result, expected_field) is None:
                raise RuntimeError(result.execution.failure_reason)
            measurements[stage] = {
                "wall_ms": elapsed_ms,
                "cpu_ms": 1000 * (after.user + after.system - before.user - before.system),
                "evaluation_ms": result.execution.evaluation_ms,
                "forecast_calls": folds if cached is None else 0,
                "source": "saved" if cached is not None else "computed",
            }
            print(f"{stage}: {result.execution.status}, {result.execution.score_count} scores", flush=True)
            return result

        stage = "calibration"
        calibrated = calibrations.cached(dataset, model)
        measure(lambda: calibrations.prepare(dataset, model), "profile", 30,
                calibrated if calibrated and calibrated.profile else None)
        stage = "clean"
        saved_clean = results.cached_model(dataset, model)
        clean = measure(lambda: results.evaluate(dataset, model), "run", 28,
                        saved_clean if saved_clean and saved_clean.run else None)
        for preset in InputOutagePreset:
            stage = preset.value
            cached = results.cached_outage(dataset, model, clean.run, preset)
            measure(lambda: results.historical_outage(dataset, model, preset), "outcome",
                    0 if preset == InputOutagePreset.NONE else 28, cached if cached and cached.outcome else None)
    finally:
        finished.set()
        monitor.join()
    args.profile.write_text(json.dumps({
        "model": MODEL_NAME, "revision": REVISION, "fixture_sha256": dataset.metadata.sha256,
        "rss_before_initialization_bytes": baseline_rss, "peak_rss_by_stage_bytes": peaks,
        "stages": measurements, "dependencies": {
            name: version(name) for name in (
                "chronos-forecasting", "torch", "transformers", "numpy", "accelerate",
                "huggingface-hub", "safetensors", "psutil",
            )
        },
    }, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
