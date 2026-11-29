from collections.abc import Sequence

import numpy as np
from statsforecast.models import SeasonalNaive


def forecast_seasonal_naive(
    available_history: Sequence[float], season_hours: int, steps: int
) -> np.ndarray:
    model = SeasonalNaive(season_length=season_hours)
    history = np.asarray(available_history, dtype=float)
    predictions = model.forecast(y=history, h=steps)["mean"]
    if len(predictions) != steps or not np.isfinite(predictions).all():
        raise RuntimeError("Seasonal Naive returned an incomplete or non-finite forecast")
    return predictions
