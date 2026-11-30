from collections.abc import Sequence
from datetime import datetime, timedelta

import lightgbm as lgb
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

LAG_AGES = (0, 1, 2, 23, 47, 167)
ROLLING_WINDOWS = (24, 168)
TARGET_LAGS = (24, 168)
HISTORY_HOURS = 168
TRAINING_CUTOFF_UTC_HOUR = 23
BOOSTING_ROUNDS = 180
PARAMETERS = (
    ("objective", "regression_l1"),
    ("boosting_type", "gbdt"),
    ("learning_rate", 0.05),
    ("num_leaves", 31),
    ("max_depth", 6),
    ("min_data_in_leaf", 40),
    ("max_bin", 127),
    ("lambda_l2", 1.0),
    ("feature_fraction", 1.0),
    ("bagging_fraction", 1.0),
    ("bagging_freq", 0),
    ("device_type", "cpu"),
    ("num_threads", 1),
    ("deterministic", True),
    ("force_col_wise", True),
    ("seed", 42),
    ("data_random_seed", 42),
    ("feature_fraction_seed", 42),
    ("bagging_seed", 42),
    ("verbosity", -1),
)
FEATURE_NAMES = (
    "step_from_available_cutoff",
    *(f"available_age_{age}" for age in LAG_AGES),
    *(f"trailing_{stat}_{window}h" for window in ROLLING_WINDOWS for stat in ("mean", "sd")),
    *(f"known_target_lag_{lag}h" for lag in TARGET_LAGS),
    "target_hour_sin", "target_hour_cos", "target_weekday_sin", "target_weekday_cos", "target_is_weekend",
)
LIGHTGBM_SETTINGS = PARAMETERS + (
    ("feature_protocol_version", 1),
    ("boosting_rounds", BOOSTING_ROUNDS),
    ("training_cutoff_utc_hour", TRAINING_CUTOFF_UTC_HOUR),
    ("lag_ages", LAG_AGES), ("rolling_windows", ROLLING_WINDOWS), ("target_lags", TARGET_LAGS),
)


def historical_training_rows(first_hour: int, length: int, steps: int) -> tuple[np.ndarray, np.ndarray]:
    cutoffs = np.arange(HISTORY_HOURS - 1, length - 1)
    daily_cutoffs = cutoffs[(first_hour + cutoffs) % 24 == TRAINING_CUTOFF_UTC_HOUR]
    row_cutoffs = np.repeat(daily_cutoffs, steps)
    row_steps = np.tile(np.arange(1, steps + 1), len(daily_cutoffs))
    label_available = row_cutoffs + row_steps < length
    return row_cutoffs[label_available], row_steps[label_available]


def feature_matrix(
    history: np.ndarray, first_hour: int, cutoffs: np.ndarray, steps: np.ndarray,
) -> np.ndarray:
    target_indices = cutoffs + steps
    columns = [steps, *(history[cutoffs - age] for age in LAG_AGES)]

    for width in ROLLING_WINDOWS:
        trailing = sliding_window_view(history, width)[cutoffs - (width - 1)]
        columns.extend((trailing.mean(axis=1), trailing.std(axis=1)))

    for lag in TARGET_LAGS:
        source_indices = target_indices - lag
        known = (source_indices >= 0) & (source_indices <= cutoffs)
        aligned_lag = np.full(len(cutoffs), np.nan)
        # Filter the source indices before reading demand. At step 25, target minus 24 is unobserved.
        aligned_lag[known] = history[source_indices[known]]
        columns.append(aligned_lag)

    utc_hours = first_hour + target_indices
    target_hour = utc_hours % 24
    # 1970-01-01 was a Thursday. Weekdays here start on Monday.
    target_weekday = (utc_hours // 24 + 3) % 7
    hour_angle = target_hour * (2 * np.pi / 24)
    weekday_angle = target_weekday * (2 * np.pi / 7)
    columns.extend((np.sin(hour_angle), np.cos(hour_angle), np.sin(weekday_angle), np.cos(weekday_angle), target_weekday >= 5))
    return np.column_stack(columns)


def predict_lightgbm(available_history: Sequence[float], steps: int, history_end: datetime) -> np.ndarray:
    if history_end.utcoffset() != timedelta(0) or history_end.minute or history_end.second or history_end.microsecond:
        raise ValueError("LightGBM requires an hourly UTC history cutoff")
    history = np.asarray(available_history, dtype=float)
    first_hour = int(history_end.timestamp()) // 3600 - (len(history) - 1)
    train_cutoffs, train_steps = historical_training_rows(first_hour, len(history), steps)
    return fit_direct_forecast(history, first_hour, steps, train_cutoffs, train_steps, BOOSTING_ROUNDS)


def fit_direct_forecast(
    history: np.ndarray, first_hour: int, steps: int, train_cutoffs: np.ndarray, train_steps: np.ndarray, rounds: int,
) -> np.ndarray:
    if not len(train_cutoffs):
        raise ValueError("LightGBM has no historical issue/lead rows with available labels")

    train_features = feature_matrix(history, first_hour, train_cutoffs, train_steps)
    labels = history[train_cutoffs + train_steps]
    train_set = lgb.Dataset(train_features, label=labels, feature_name=list(FEATURE_NAMES))
    model = lgb.train(dict(PARAMETERS), train_set, num_boost_round=rounds)
    forecast_features = feature_matrix(history, first_hour, np.full(steps, len(history) - 1), np.arange(1, steps + 1))
    forecasts = np.asarray(model.predict(forecast_features, num_threads=1))
    if forecasts.shape != (steps,) or not np.isfinite(forecasts).all():
        raise RuntimeError("LightGBM returned an incomplete or non-finite forecast")
    return forecasts
