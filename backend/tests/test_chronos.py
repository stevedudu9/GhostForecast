from dataclasses import replace
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path

import numpy as np
import pytest
from hypothesis import given, settings, strategies as st

from ghostforecast.calibration import CALIBRATION_ORIGINS, LAST_MATURITY, calibration_history
from ghostforecast.chronos_model import CONTEXT_HOURS, ChronosAdapter, ChronosError, verify_checkpoint
from ghostforecast.comparison import DemoModelResults
from ghostforecast.data import Observation, load_demo_dataset
from ghostforecast.evaluation import CONFIG, FINAL_ORIGINS, evaluate_model
from ghostforecast.model_ids import ModelId

ISSUE = datetime(2024, 10, 1, tzinfo=timezone.utc)
CUTOFF = ISSUE - timedelta(hours=1)


def test_missing_and_tampered_artifacts(tmp_path, monkeypatch):
    monkeypatch.delenv("GHOSTFORECAST_CHRONOS_MODEL_DIR", raising=False)
    adapter = ChronosAdapter()
    with pytest.raises(ChronosError, match="precomputed"):
        adapter.predict([1.0], 25, history_end=CUTOFF)
    with pytest.raises(ChronosError, match="missing"):
        verify_checkpoint(tmp_path)
    (tmp_path / "config.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ChronosError, match="checksum"):
        verify_checkpoint(tmp_path)
    result = DemoModelResults(None).evaluate(load_demo_dataset(), ModelId.CHRONOS_BOLT)
    assert result.run is None
    assert result.execution.failed_issue_at == FINAL_ORIGINS[0]
    assert result.execution.score_count == 0
    assert "precomputed" in result.execution.failure_reason


@pytest.mark.parametrize("history,steps", [([], 25), ([float("nan")], 25), ([1.0], 0), ([1.0], 65)])
def test_invalid_context_or_horizon(history, steps):
    with pytest.raises(ChronosError):
        ChronosAdapter().predict(history, steps, history_end=CUTOFF)


@given(st.floats(min_value=-1_000_000, max_value=1_000_000, allow_nan=False))
@settings(max_examples=12, derandomize=True)
def test_evaluator_cutoff_passed_to_chronos_before_any_future_values(delta):
    class CutoffProbe:
        def predict(self, history, steps, *, history_end):
            assert history_end == CUTOFF
            assert steps == 25
            assert history[-1] == 5000
            assert len(history) == CONTEXT_HOURS + 1
            return np.arange(steps)

    sample = tuple(Observation(CUTOFF + timedelta(hours=index), 5000.0 + delta if index > 0 else 5000.0)
                   for index in range(-CONTEXT_HOURS, 26))
    fold, = evaluate_model(sample, CutoffProbe(), (ISSUE,))
    assert [point.forecast_mw for point in fold.points] == list(range(1, 25))
    assert [point.target_at for point in fold.points] == [ISSUE + timedelta(hours=lead) for lead in range(1, 25)]


def test_calibration_and_final_scopes_are_separate():
    dataset = load_demo_dataset()
    assert len(CALIBRATION_ORIGINS) * CONFIG.horizon_hours == 720
    assert len(FINAL_ORIGINS) * CONFIG.horizon_hours == 672
    assert max(point.timestamp for point in calibration_history(dataset)) < LAST_MATURITY
    assert LAST_MATURITY <= FINAL_ORIGINS[0] - timedelta(hours=CONFIG.availability_lag_hours)


@pytest.fixture
def real_adapter():
    if not os.environ.get("GHOSTFORECAST_CHRONOS_MODEL_DIR"):
        pytest.skip("Provide the pinned checkpoint and offline dependencies to exercise genuine inference")
    verify_checkpoint(Path(os.environ["GHOSTFORECAST_CHRONOS_MODEL_DIR"]))
    return ChronosAdapter()


def test_genuine_native_inference_and_repeatability(real_adapter):
    dataset = load_demo_dataset()
    # This test uses a calibration origin, never a variant or context selection based on final accuracy.
    issue = CALIBRATION_ORIGINS[0]
    cutoff = issue - timedelta(hours=CONFIG.availability_lag_hours)
    history = [point.demand_mw for point in dataset.observations if point.timestamp <= cutoff]
    actual = real_adapter.predict(history, 25, history_end=cutoff)
    oldest_changed = [-1e8] * (len(history) - CONTEXT_HOURS) + history[-CONTEXT_HOURS:]
    repeated = real_adapter.predict(oldest_changed, 25, history_end=cutoff)
    assert actual.shape == (25,) and np.isfinite(actual).all()
    assert np.ptp(actual) > 0
    np.testing.assert_array_equal(actual, repeated)
    fold, = evaluate_model(dataset.observations, real_adapter, (issue,))
    changed = tuple(replace(point, demand_mw=point.demand_mw + 20_000) if point.timestamp > cutoff else point
                    for point in dataset.observations)
    changed_fold, = evaluate_model(changed, real_adapter, (issue,))
    assert tuple(point.forecast_mw for point in fold.points) == tuple(point.forecast_mw for point in changed_fold.points)
    assert tuple(point.forecast_mw for point in fold.points) == tuple(actual[1:])
    assert all(after.actual_mw - before.actual_mw == 20_000
               for before, after in zip(fold.points, changed_fold.points, strict=True))


def test_inference_failure_surfaces_without_substitute(real_adapter, monkeypatch):
    from ghostforecast import chronos_model

    class FailingPipeline:
        def predict_quantiles(self, *args, **kwargs):
            raise RuntimeError("inference failed")

    monkeypatch.setattr(chronos_model, "load_pipeline", lambda _: FailingPipeline())
    result = DemoModelResults(None).evaluate(load_demo_dataset(), ModelId.CHRONOS_BOLT)
    assert result.run is None and result.execution.status == "unavailable"
    assert result.execution.failed_issue_at == FINAL_ORIGINS[0]
    assert result.execution.failure_reason == "Chronos inference failed for this forecast origin."
