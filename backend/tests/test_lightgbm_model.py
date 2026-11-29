from datetime import datetime, timedelta, timezone

import numpy as np
from hypothesis import given, settings, strategies as st

from ghostforecast.data import HOUR, Observation
from ghostforecast.evaluation import MIN_HISTORY_HOURS, evaluate_model
from ghostforecast.lightgbm_model import FEATURE_NAMES, feature_matrix, historical_training_rows
from ghostforecast.models import MODEL_ADAPTERS, ModelId


def test_each_step_uses_only_known_target_lags_and_trailing_windows() -> None:
    history = np.arange(1, 301, dtype=float)
    end = 215
    first_hour = 0
    steps = np.arange(1, 26)
    matrix = feature_matrix(history, first_hour, np.full(len(steps), end), steps)

    def feature(name: str) -> np.ndarray:
        return matrix[:, FEATURE_NAMES.index(name)]

    np.testing.assert_array_equal(feature("available_age_0"), history[end])
    np.testing.assert_array_equal(feature("trailing_mean_24h"), history[end - 23 : end + 1].mean())
    np.testing.assert_array_equal(feature("trailing_sd_168h"), history[end - 167 : end + 1].std())
    np.testing.assert_array_equal(feature("known_target_lag_168h"), history[end + steps - 168])
    np.testing.assert_array_equal(feature("known_target_lag_24h")[:-1], history[end + steps[:-1] - 24])
    assert np.isnan(feature("known_target_lag_24h")[-1])
    np.testing.assert_allclose(feature("target_hour_sin")[0], 0, atol=1e-12)
    np.testing.assert_allclose(feature("target_hour_cos")[0], 1, atol=1e-12)


def test_historical_labels_must_have_matured_by_the_outer_cutoff() -> None:
    first_hour = 0
    length = 24 * 12
    cutoffs, steps = historical_training_rows(first_hour, length, 25)

    assert ((first_hour + cutoffs) % 24 == 23).all()
    assert (cutoffs + steps < length).all()
    assert cutoffs.max() == length - 25
    assert set(steps[cutoffs == cutoffs.max()]) == set(range(1, 25))
    assert set(steps[cutoffs == cutoffs.max() - 24]) == set(range(1, 26))


@settings(max_examples=24, derandomize=True)
@given(cutoff=st.integers(167, 400), first_hour=st.integers(0, 600), increase=st.integers(1, 4000))
def test_features_ignore_future_values_at_all_steps(cutoff: int, first_hour: int, increase: int) -> None:
    source = np.arange(500, dtype=float)
    changed = source.copy()
    changed[cutoff + 1 :] += increase
    steps = np.arange(1, 26)
    cutoffs = np.full(len(steps), cutoff)

    np.testing.assert_array_equal(
        feature_matrix(source, first_hour, cutoffs, steps),
        feature_matrix(changed, first_hour, cutoffs, steps),
    )


def test_lightgbm_fold_refits_identically_when_unavailable_observations_change() -> None:
    issue = datetime(2024, 11, 25, tzinfo=timezone.utc)
    start = issue - MIN_HISTORY_HOURS * HOUR
    series = tuple(
        Observation(start + timedelta(hours=index), 5000.0 + 15 * (index % 24) + 3 * (index % 168))
        for index in range(MIN_HISTORY_HOURS + 25)
    )
    changed = tuple(
        Observation(point.timestamp, point.demand_mw + (1000 if point.timestamp >= issue else 0))
        for point in series
    )
    adapter = MODEL_ADAPTERS[ModelId.LIGHTGBM]
    original, = evaluate_model(series, adapter, (issue,))
    repeated, = evaluate_model(changed, adapter, (issue,))

    assert original.train_end_at == issue - HOUR
    assert [point.target_at for point in original.points] == [issue + lead * HOUR for lead in range(1, 25)]
    assert np.isfinite([point.forecast_mw for point in original.points]).all()
    np.testing.assert_array_equal(
        [point.forecast_mw for point in original.points], [point.forecast_mw for point in repeated.points],
    )
    assert all(updated.actual_mw - old.actual_mw == 1000 for old, updated in zip(original.points, repeated.points, strict=True))
