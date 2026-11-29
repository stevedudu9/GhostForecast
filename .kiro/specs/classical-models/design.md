# Classical model comparison protocol

## Settings frozen before final evaluation

The development-origin probe issued at 2024-10-23 00:00 UTC and supplied only the 2,568 observations available by 23:00 UTC on the previous day. The probe checked runtime and finite output, without scoring any final targets. Freeze the following before running the final benchmark.

| Model | Fixed configuration |
| --- | --- |
| Seasonal Naive | Existing seasonal lag of 168 UTC hours |
| AutoETS | 24-hour season, `ZZZ` automatic error, trend, and seasonality selection |
| AutoARIMA | 24-hour season, AICc, approximate stepwise search with 12 candidates, maximum `p/q` of 3, maximum `P/Q` of 1, initial `p/q/P/Q` of 1 |

StatsForecast 2.1.1 fits each model separately on each fold's expanding available history. One BLAS thread is used per challenger fit. Auto-model selection within a fold sees its training prefix only. Other library settings retain the pinned version's defaults.

## Comparison

Use the existing cutoff, origins, leads, pinned observations, and `outcome_shock` v1 presets and tolerance. Scenario scoring reuses the clean forecast rows for each model. A failed fold invalidates the model's pooled comparison, with the failed issue and completed score count available in the API and UI. Unique StatsForecast warning messages are available alongside finite, complete results.

The per-model endpoints return a clean or scenario result and the measured full clean evaluation duration. Scenario endpoints separately time target transformation and scoring. The local benchmark command and API use the same evaluator and cache keyed by the model run identity. Successful runs are persisted under the Git-ignored artifacts directory so the demo can reuse the computed rows. Timings describe the recorded calculation and exclude time spent waiting for another model.

## Implementation files

- Backend adapter, evaluation, result cache, and endpoints in `backend/ghostforecast/{models,evaluation,comparison,api}.py`, dependency declarations in `backend/pyproject.toml`, and coverage in `backend/tests/test_model_comparison.py`.
- API types and client calls in `frontend/src/api/{baseline,modelComparison,outcomeShock}.ts`, result state in `frontend/src/App.tsx`, presentation in `frontend/src/features/demo/{Dataset,Backtest,StressTest,ModelComparison}.tsx` and `frontend/src/styles.css`.
- Reproduction instructions in `README.md`, the benchmark command in `scripts/evaluate_model_benchmark.py`, and this protocol.
