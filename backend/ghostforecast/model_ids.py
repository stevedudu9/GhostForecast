"""Model identities shared by scoring-only and fitting runtimes."""

from enum import StrEnum


class ModelId(StrEnum):
    SEASONAL_NAIVE = "seasonal_naive"
    AUTO_ETS = "auto_ets"
    AUTO_ARIMA = "auto_arima"
    LIGHTGBM = "lightgbm"
    CHRONOS_BOLT = "chronos_bolt"
