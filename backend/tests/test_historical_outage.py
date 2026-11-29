from dataclasses import replace
from datetime import datetime
from math import fsum

import numpy as np
import pytest
from fastapi.testclient import TestClient
from hypothesis import given, settings, strategies as st

from ghostforecast import api, comparison
from ghostforecast.data import HOUR, DemoDataError, load_demo_dataset
from ghostforecast.evaluation import FINAL_ORIGINS, evaluate_model, model_run_id, run_demo_baseline, summarize
from ghostforecast.models import MODEL_ADAPTERS, ModelId
from ghostforecast.outages import (
    OUTAGE_CONFIGS, InputOutagePreset, InsufficientOutageHistory, corrupt_history,
    evaluate_outage_forecasts, historical_outage_run_id, score_historical_outage,
)
from test_model_comparison import synthetic_dataset

OUTAGE_BOUNDS = {
    InputOutagePreset.RECENT_6H: (6, 1),
    InputOutagePreset.RECENT_24H: (24, 1),
    InputOutagePreset.WEEKLY_REFERENCE_24H: (167, 144),
}


@settings(max_examples=40, derandomize=True)
@given(extra=st.integers(0, 100), scale=st.integers(1, 80), preset=st.sampled_from(list(InputOutagePreset)))
def test_mask_only_replaces_the_declared_window_with_the_earlier_donor(extra, scale, preset) -> None:
    issue = FINAL_ORIGINS[0]
    cutoff = issue - HOUR
    history = [1000 + (index * scale) % 101 for index in range(180 + extra)]
    original = history[:]
    result, evidence = corrupt_history(history, cutoff, OUTAGE_CONFIGS[preset])

    assert history == original
    if preset is InputOutagePreset.NONE:
        assert result == original
        assert not evidence
        return

    start, end = OUTAGE_BOUNDS[preset]
    donor = original[-start - 1]
    expected = original[:]
    for offset in range(start, end - 1, -1):
        expected[-offset] = donor
    assert result == expected
    assert [point.timestamp_at for point in evidence] == [
        issue - offset * HOUR for offset in range(start + 1, end - 1, -1)
    ]
    assert not evidence[0].masked
    assert all(point.masked for point in evidence[1:])
    assert all(point.input_mw == donor for point in evidence)
    assert [point.observed_mw for point in evidence] == original[-start - 1:len(original) - end + 1]


@settings(max_examples=16, derandomize=True)
@given(preset=st.sampled_from(list(InputOutagePreset)), delta=st.integers(1, 1500))
def test_post_cutoff_mutation_changes_only_scoring_targets_of_fixed_origin(preset, delta) -> None:
    dataset = synthetic_dataset()
    issue = FINAL_ORIGINS[0]
    config = OUTAGE_CONFIGS[preset]
    adapter = MODEL_ADAPTERS[ModelId.SEASONAL_NAIVE]
    shifts = tuple(
        replace(point, demand_mw=point.demand_mw + delta) if point.timestamp >= issue else point
        for point in dataset.observations
    )
    available = [point.demand_mw for point in dataset.observations if point.timestamp < issue]
    expected, evidence = corrupt_history(available, issue - HOUR, config)

    class CheckingAdapter:
        def predict(self, history, steps, *, history_end):
            assert history_end == issue - HOUR
            assert len(history) == len(available)
            assert history == expected
            return adapter.predict(history, steps, history_end=history_end)

    def transform(history, cutoff):
        modified, trace = corrupt_history(history, cutoff, config)
        assert trace == evidence
        return modified

    given_history = CheckingAdapter()
    before, = evaluate_model(dataset.observations, given_history, (issue,), transform_history=transform)
    after, = evaluate_model(shifts, given_history, (issue,), transform_history=transform)
    for lead, (old, new) in enumerate(zip(before.points, after.points, strict=True), 1):
        assert old.target_at == new.target_at == issue + lead * HOUR
        assert old.forecast_mw == new.forecast_mw
        assert new.actual_mw == old.actual_mw + delta


def test_missing_or_invalid_earlier_donor_fails_explicitly() -> None:
    config = OUTAGE_CONFIGS[InputOutagePreset.RECENT_6H]
    for history in ([9000.0] * 6, [float("nan")] + [9000.0] * 6):
        with pytest.raises(InsufficientOutageHistory, match="No valid observation before"):
            corrupt_history(history, FINAL_ORIGINS[0] - HOUR, config)


def test_zero_baseline_mae_and_unmatched_targets() -> None:
    dataset = synthetic_dataset()
    clean = run_demo_baseline(dataset)
    assert clean.summary.mae_mw == 0  # This synthetic series repeats every 168 hours.
    adapter = MODEL_ADAPTERS[ModelId.SEASONAL_NAIVE]
    config = OUTAGE_CONFIGS[InputOutagePreset.WEEKLY_REFERENCE_24H]
    forecasts, evidence = evaluate_outage_forecasts(dataset, adapter, clean, config)
    outage = score_historical_outage(clean, config, forecasts, evidence)
    assert outage == score_historical_outage(clean, config, *evaluate_outage_forecasts(dataset, adapter, clean, config))
    assert outage.summary.mae_change_mw > 0
    assert outage.summary.degradation_percent is None
    assert not outage.within_tolerance
    assert clean.summary == summarize(clean.folds)

    first, *later = forecasts
    invalid = replace(first.points[0], actual_mw=0)
    with pytest.raises(ValueError, match="identical observed targets"):
        score_historical_outage(clean, config, (replace(first, points=(invalid, *first.points[1:])), *later), evidence)


def test_api_refits_and_caches_completed_runs_but_reports_partial_fits(tmp_path, monkeypatch) -> None:
    dataset = synthetic_dataset()
    model = ModelId.AUTO_ETS
    store = comparison.DemoModelResults(tmp_path)
    monkeypatch.setattr(api, "_verified_dataset", lambda: dataset)
    monkeypatch.setattr(api, "model_results", store)
    clean_prefixes = {
        issue - HOUR: tuple(point.demand_mw for point in dataset.observations if point.timestamp < issue)
        for issue in FINAL_ORIGINS
    }
    failed_cutoffs = {FINAL_ORIGINS[1] - HOUR}
    outage_calls = []

    class Adapter:
        season_hours = 24
        label = "AutoETS"
        settings = (("test", True),)

        def predict(self, history, steps, *, history_end):
            if tuple(history) != clean_prefixes[history_end]:
                outage_calls.append(history_end)
                if history_end in failed_cutoffs:
                    raise RuntimeError("Test-only model failure")
            return np.full(steps, history[-1])

    monkeypatch.setitem(MODEL_ADAPTERS, model, Adapter())
    route = f"/api/v1/demo/models/{model}/historical-outage"
    with TestClient(api.app) as client:
        assert client.get(route, params={"preset": "recent_12h"}).status_code == 422
        clean = client.get(f"/api/v1/demo/models/{model}").json()
        none = client.get(route, params={"preset": "none"}).json()
        assert not outage_calls
        assert none["execution"]["evaluation_ms"] == 0
        assert none["outcome"]["summary"]["stressed_mae_mw"] == clean["run"]["summary"]["mae_mw"]

        failed = client.get(route, params={"preset": "recent_6h"}).json()
        assert failed["outcome"] is None
        assert failed["execution"]["status"] == "unavailable"
        assert failed["execution"]["failure_reason"] == "The forecast fit failed."
        assert failed["execution"]["failed_issue_at"] == "2024-11-26T00:00:00Z"
        assert failed["execution"]["score_count"] == 24
        assert failed["execution"]["expected_score_count"] == 672
        assert client.get(f"/api/v1/demo/models/{model}").json() == clean

        failed_cutoffs.clear()
        outage_calls.clear()
        ready = client.get(route, params={"preset": "recent_6h"}).json()
        assert outage_calls == [issue - HOUR for issue in FINAL_ORIGINS]
        assert ready["execution"]["status"] == "ready"
        assert ready["outcome"]["summary"]["mae_change_mw"] != 0
        monkeypatch.setattr(api, "model_results", comparison.DemoModelResults(tmp_path))
        assert client.get(route, params={"preset": "recent_6h"}).json() == ready
        assert len(outage_calls) == 28


def test_api_reports_insufficient_history_before_refitting(monkeypatch) -> None:
    dataset = synthetic_dataset()
    short_history = replace(dataset, observations=dataset.observations[1:])
    monkeypatch.setattr(api, "_verified_dataset", lambda: short_history)
    monkeypatch.setattr(api, "model_results", comparison.DemoModelResults(None))
    with TestClient(api.app) as client:
        response = client.get("/api/v1/demo/models/seasonal_naive/historical-outage", params={"preset": "recent_6h"})

    response.raise_for_status()
    result = response.json()
    assert result["outcome"] is None
    assert result["execution"]["status"] == "unavailable"
    assert result["execution"]["score_count"] == 0
    assert result["execution"]["failed_issue_at"] == "2024-11-25T00:00:00Z"
    assert result["execution"]["failure_reason"] == (
        "Clean benchmark unavailable. Available history is incomplete or below the minimum training length."
    )


def test_pinned_api_has_matched_real_outage_scores_for_all_models(monkeypatch) -> None:
    try:
        dataset = load_demo_dataset()
    except DemoDataError as error:
        if error.code == "DEMO_DATA_MISSING":
            pytest.skip("Prepare the pinned electricity fixture to verify measured outage results")
        raise

    for model in ModelId:
        clean_id = model_run_id(dataset, model)
        for config in OUTAGE_CONFIGS.values():
            identity = historical_outage_run_id(clean_id, config)
            if not (comparison.ARTIFACT_DIR / f"outage-{identity}.json").is_file():
                pytest.skip("Generate all historical outage benchmarks with scripts/evaluate_model_benchmark.py")

    observed = {row.timestamp: row.demand_mw for row in dataset.observations}
    monkeypatch.setattr(api, "model_results", comparison.DemoModelResults())
    with TestClient(api.app) as client:
        for model in ModelId:
            clean_path = f"/api/v1/demo/models/{model}"
            clean = client.get(clean_path).json()["run"]
            for preset in InputOutagePreset:
                first = client.get(f"{clean_path}/historical-outage", params={"preset": preset})
                first.raise_for_status()
                assert client.get(f"{clean_path}/historical-outage", params={"preset": preset}).content == first.content
                result = first.json()
                outcome = result["outcome"]
                assert outcome["baseline_run_id"] == clean["run_id"]
                assert result["execution"]["score_count"] == 672
                assert (result["execution"]["evaluation_ms"] == 0) is (preset == InputOutagePreset.NONE)
                assert result["scoring_ms"] >= 0
                errors = []
                for clean_fold, fold in zip(clean["folds"], outcome["folds"], strict=True):
                    assert fold["issue_at"] == clean_fold["issue_at"]
                    assert fold["train_end_at"] == clean_fold["train_end_at"]
                    issue = datetime.fromisoformat(fold["issue_at"])
                    if preset in OUTAGE_BOUNDS:
                        start, end = OUTAGE_BOUNDS[preset]
                        donor = observed[issue - (start + 1) * HOUR]
                        assert fold["history"][0]["timestamp_at"] == (issue - (start + 1) * HOUR).isoformat().replace("+00:00", "Z")
                        assert len(fold["history"]) == start - end + 2
                        assert all(row["input_mw"] == donor for row in fold["history"])
                        for row in fold["history"]:
                            assert row["observed_mw"] == observed[datetime.fromisoformat(row["timestamp_at"])]
                    else:
                        assert fold["history"] == []

                    for reference, point in zip(clean_fold["points"], fold["points"], strict=True):
                        assert {key: point[key] for key in reference} == reference
                        assert observed[datetime.fromisoformat(point["target_at"])] == point["actual_mw"]
                        if preset == InputOutagePreset.NONE or (
                            model == ModelId.SEASONAL_NAIVE and preset != InputOutagePreset.WEEKLY_REFERENCE_24H
                        ):
                            assert point["corrupted_forecast_mw"] == point["forecast_mw"]
                        elif model == ModelId.SEASONAL_NAIVE:
                            assert point["corrupted_forecast_mw"] == observed[issue - 168 * HOUR]
                        errors.append(point["corrupted_forecast_mw"] - point["actual_mw"])

                clean_mae = clean["summary"]["mae_mw"]
                mae = fsum(map(abs, errors)) / 672
                assert outcome["summary"]["changed_target_count"] == 0
                assert outcome["summary"]["clean_mae_mw"] == clean_mae
                assert outcome["summary"]["stressed_mae_mw"] == pytest.approx(mae)
                assert outcome["summary"]["degradation_percent"] == pytest.approx((mae / clean_mae - 1) * 100)
                assert outcome["corrupted_signed_errors"]["mean_forecast_error_mw"] == pytest.approx(fsum(errors) / 672)
            assert client.get(clean_path).json()["run"] == clean
