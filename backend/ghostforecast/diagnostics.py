from collections.abc import Sequence
from dataclasses import dataclass
from math import fsum

from .evaluation import BaselineRun
from .scenarios import OutcomeShockRun


@dataclass(frozen=True)
class SignedErrors:
    mean_forecast_error_mw: float
    overforecast_count: int
    score_count: int


@dataclass(frozen=True)
class ShockDiagnostics:
    clean: SignedErrors
    stressed: SignedErrors
    affected_clean: SignedErrors
    affected_stressed: SignedErrors
    affected_improved_count: int
    affected_worsened_count: int


def summarize_signed_errors(errors: Sequence[float]) -> SignedErrors:
    return SignedErrors(fsum(errors) / len(errors), sum(error > 0 for error in errors), len(errors))


def clean_signed_errors(run: BaselineRun) -> SignedErrors:
    return summarize_signed_errors([point.forecast_mw - point.actual_mw for fold in run.folds for point in fold.points])


def shock_diagnostics(run: OutcomeShockRun) -> ShockDiagnostics:
    clean_errors = []
    stressed_errors = []
    affected_clean = []
    affected_stressed = []
    for fold in run.folds:
        for point in fold.points:
            clean_error = point.forecast_mw - point.actual_mw
            stressed_error = point.forecast_mw - point.simulated_target_mw
            clean_errors.append(clean_error)
            stressed_errors.append(stressed_error)
            if run.config.first_affected_lead <= point.lead_hour <= run.config.last_affected_lead:
                affected_clean.append(clean_error)
                affected_stressed.append(stressed_error)

    pairs = list(zip(affected_clean, affected_stressed, strict=True))
    return ShockDiagnostics(
        clean=summarize_signed_errors(clean_errors), stressed=summarize_signed_errors(stressed_errors),
        affected_clean=summarize_signed_errors(affected_clean), affected_stressed=summarize_signed_errors(affected_stressed),
        affected_improved_count=sum(abs(stressed) < abs(clean) for clean, stressed in pairs),
        affected_worsened_count=sum(abs(stressed) > abs(clean) for clean, stressed in pairs),
    )
