# Product requirements

## Purpose

GhostForecast helps someone responsible for an electricity-demand forecast answer two questions. How well did the forecast perform on unseen periods, and which controlled shifts make its errors or uncertainty unacceptable? The Frankenstein entry combines forecasting, fault-injection-style stress tests, and an investigator that can explain measured failures.

**Primary user.** A forecaster or analyst evaluating an hourly demand model before relying on it. A judge should be able to follow the same workflow from the bundled demo configuration.

## First vertical slice

1. Open the demo and select **Run baseline**. The browser requests the fixed electricity backtest from FastAPI.
2. View the pooled MAE, the number of scored forecasts, and the horizon and evaluation dates. Inspect any fold in a Plotly chart of observed versus forecast demand, with timestamps labeled in UTC.
3. See the source, unit, model, and data vintage. If the demo file is missing or invalid, see a clear data-preparation error with a retry path.

### Acceptance criteria

- The demo uses a validated, versioned EIA-930 New England hourly demand fixture prepared locally. The app labels the run as a retrospective snapshot backtest and states its availability assumption. See [data preparation](ARCHITECTURE.md#electricity-fixture).
- The evaluation produces 28 daily origins with 24 future scores each, for 672 scored forecasts. A fold with invalid data fails validation. The browser shows the computed pooled MAE in MW and the score count.
- Seasonal Naive forecasts repeat the corresponding hour from the previous week. Pytest verifies a hand-computed forecast and MAE. A cutoff property test verifies that changing unavailable observations leaves forecasts at that origin unchanged.
- Plotly renders one selected fold from real API points, with an origin selector and both traces. The browser shows a loading state, a usable error state, and the numeric result after retrying a repaired request.
- The first slice runs locally without credentials or network requests after dependencies and the fixture are prepared. A clean setup can reconstruct the same scored rows and MAE from the same fixture and dependency versions.

## Hackathon demo after the slice

| Capability | Demonstrable behavior |
| --- | --- |
| Model comparison | Add a StatsForecast challenger, then AutoARIMA, AutoETS, and LightGBM as time allows. Always show Seasonal Naive on the same evaluation. |
| Stress scenarios | Pick a preset, severity, and affected window. Outcome shocks move the simulated scoring target with forecasts fixed. Input corruption modifies observed history and triggers refitting or forecast regeneration while retaining observed targets. |
| Survival matrix | Compare models across a clean reference and stress presets. Show stressed MAE, degradation from the same model's clean MAE, and the result of a stated survival threshold. Select a cell to inspect the affected fold and denominators. |
| Conformal calibration | Add a clearly labeled nominal interval and show its measured coverage and average width on the clean final sample and under stress. |
| Investigator | Summarize the most relevant comparison, the scenario assumptions, and their evidence. Report unavailable or incomplete results explicitly. |

The demo explains conditional sensitivity under simulated scenarios. It makes no causal or operational risk guarantees. First-release scope is one series, fixed presets, one local user workflow, and no uploads, production inference, authentication, or database. See the [roadmap](ROADMAP.md) for the minimum demo and fallback priorities.
