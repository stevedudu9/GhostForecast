from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol

import numpy as np
from statsforecast.models import AutoARIMA, AutoETS, SeasonalNaive

from .lightgbm_model import HISTORY_HOURS, LIGHTGBM_SETTINGS, predict_lightgbm


class ModelId(StrEnum):
    SEASONAL_NAIVE = "seasonal_naive"
    AUTO_ETS = "auto_ets"
    AUTO_ARIMA = "auto_arima"
    LIGHTGBM = "lightgbm"


class ForecastAdapter(Protocol):
    @property
    def model_id(self) -> ModelId: ...

    @property
    def season_hours(self) -> int: ...

    def predict(self, available_history: Sequence[float], steps: int, *, history_end: datetime) -> np.ndarray: ...


class StatsForecastModel(Protocol):
    def forecast(self, y: np.ndarray, h: int) -> dict[str, np.ndarray]: ...


@dataclass(frozen=True)
class StatsForecastAdapter:
    model_id: ModelId
    label: str
    season_hours: int
    factory: Callable[..., StatsForecastModel]
    settings: tuple[tuple[str, int | str | bool], ...] = ()

    def predict(self, available_history: Sequence[float], steps: int, *, history_end: datetime | None = None) -> np.ndarray:
        model = self.factory(season_length=self.season_hours, **dict(self.settings))
        history = np.asarray(available_history, dtype=float)
        predictions = model.forecast(y=history, h=steps)["mean"]
        if predictions.shape != (steps,) or not np.isfinite(predictions).all():
            raise RuntimeError(f"{self.label} returned an incomplete or non-finite forecast")
        return predictions


@dataclass(frozen=True)
class LightGBMAdapter:
    model_id = ModelId.LIGHTGBM
    label = "LightGBM"
    season_hours = HISTORY_HOURS
    settings = LIGHTGBM_SETTINGS

    def predict(self, available_history: Sequence[float], steps: int, *, history_end: datetime) -> np.ndarray:
        return predict_lightgbm(available_history, steps, history_end)


MODEL_ADAPTERS = {
    ModelId.SEASONAL_NAIVE: StatsForecastAdapter(ModelId.SEASONAL_NAIVE, "Seasonal Naive", 168, SeasonalNaive),
    ModelId.AUTO_ETS: StatsForecastAdapter(ModelId.AUTO_ETS, "AutoETS", 24, AutoETS, (("model", "ZZZ"),)),
    ModelId.AUTO_ARIMA: StatsForecastAdapter(ModelId.AUTO_ARIMA, "AutoARIMA", 24, AutoARIMA, (
        ("stepwise", True), ("approximation", True), ("nmodels", 12), ("ic", "aicc"),
        ("max_p", 3), ("max_q", 3), ("max_P", 1), ("max_Q", 1),
        ("start_p", 1), ("start_q", 1), ("start_P", 1), ("start_Q", 1),
    )),
    ModelId.LIGHTGBM: LightGBMAdapter(),
}


def forecast_seasonal_naive(
    available_history: Sequence[float], season_hours: int, steps: int
) -> np.ndarray:
    adapter = StatsForecastAdapter(ModelId.SEASONAL_NAIVE, "Seasonal Naive", season_hours, SeasonalNaive)
    return adapter.predict(available_history, steps)
