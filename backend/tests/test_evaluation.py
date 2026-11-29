from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from hypothesis import given, settings, strategies as st

from ghostforecast.data import HOUR, Observation
from ghostforecast.evaluation import (
    MIN_HISTORY_HOURS,
    FoldResult,
    ForecastPoint,
    evaluate_baseline,
    summarize,
)

START = datetime(2024, 8, 1, tzinfo=timezone.utc)
ISSUE = START + MIN_HISTORY_HOURS * HOUR


def hourly_series(slope: int = 2) -> tuple[Observation, ...]:
    return tuple(
        Observation(START + step * HOUR, 5000 + slope * step)
        for step in range(MIN_HISTORY_HOURS + 25)
    )


def test_weekly_forecast_uses_steps_two_through_twenty_five() -> None:
    (fold,) = evaluate_baseline(hourly_series(), (ISSUE,))

    assert fold.train_end_at == ISSUE - HOUR
    assert [point.lead_hour for point in fold.points] == list(range(1, 25))
    assert fold.points[0] == ForecastPoint(1, ISSUE + HOUR, 7690.0, 7354.0)
    assert fold.points[-1] == ForecastPoint(24, ISSUE + 24 * HOUR, 7736.0, 7400.0)
    assert fold.mae_mw == 336.0


@settings(max_examples=25, derandomize=True)
@given(slope=st.integers(1, 5), delta=st.integers(1, 500))
def test_changes_at_or_after_issue_cannot_change_the_forecast(slope: int, delta: int) -> None:
    original = hourly_series(slope)
    changed = tuple(
        replace(row, demand_mw=row.demand_mw + delta) if row.timestamp >= ISSUE else row
        for row in original
    ) + (Observation(original[-1].timestamp + HOUR, 20000.0),)

    (before,) = evaluate_baseline(original, (ISSUE,))
    (after,) = evaluate_baseline(changed, (ISSUE,))

    assert before.train_end_at == after.train_end_at
    assert [(p.target_at, p.forecast_mw) for p in before.points] == [
        (p.target_at, p.forecast_mw) for p in after.points
    ]
    assert after.mae_mw == before.mae_mw + delta


def test_rejects_an_issue_with_less_than_eight_weeks_of_history() -> None:
    with pytest.raises(ValueError, match="Incomplete available history"):
        evaluate_baseline(hourly_series(), (ISSUE - HOUR,))


def test_summary_weights_individual_scored_rows() -> None:
    first = FoldResult(ISSUE, ISSUE - HOUR, 3.0, (ForecastPoint(1, ISSUE + HOUR, 5, 2),))
    next_issue = ISSUE + timedelta(days=1)
    second = FoldResult(next_issue, next_issue - HOUR, 0.0, (
        ForecastPoint(1, next_issue + HOUR, 4, 4),
        ForecastPoint(2, next_issue + 2 * HOUR, 6, 6),
    ))

    summary = summarize((first, second))

    assert (summary.mae_mw, summary.score_count, summary.fold_count) == (1.0, 3, 2)
