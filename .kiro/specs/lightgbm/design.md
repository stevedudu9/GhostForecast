# LightGBM benchmark protocol

## Frozen configuration

Use LightGBM 4.7.0 on CPU, with one thread, deterministic column-wise training, and seed 42 for training, bins, feature fraction, and bagging. Use 180 boosting rounds, `regression_l1`, a 0.05 learning rate, 31 leaves, maximum depth 6, minimum 40 rows per leaf, 127 bins, and L2 regularization of 1. Use all features and rows, with no bagging, early stopping, or tuning on the final period. Freeze feature protocol v1 and these settings before evaluating LightGBM on the frozen final benchmark.

## Direct multi-step forecasting

Fit a single lead-conditioned model independently for each outer fold. At issue `c` the model receives demand through `c − 1h`. The adapter predicts steps `j = 1…25` from that cutoff in a single batch. The evaluator discards step 1 and scores steps 2–25 as leads 1–24 at `c + 1h…c + 24h`. Predictions do not feed other leads. Historical training rows use 00:00 UTC pseudo-issues with their own prior-hour cutoff `k`, and only rows with label `k + j ≤ c − 1h` enter the fit.

| Feature | Availability for a row with cutoff `k` and target `t = k + j` |
| --- | --- |
| Step from cutoff | Known before forecasting. |
| Cutoff demand lags | Actual values at offsets 0, 1, 2, 23, 47, and 167 hours before `k`, including `k` itself. They are the same across all steps for that cutoff. |
| Rolling mean and standard deviation | Trailing 24 and 168 observed hours ending at `k`, inclusive. Standard deviation uses the population definition. |
| Target-aligned demand | `t − 24h` when it is on or before `k`, which covers scored leads 1–23. It is missing at scored lead 24. `t − 168h` is available at every scored lead. The availability mask is applied to indices before demand is read. |
| Calendar | UTC target-hour and weekday sine/cosine pairs and a weekend flag. These depend on the scheduled timestamp alone. |

All models keep the existing origins, information cutoffs, 24 scored leads, and realised targets. Scenario version 1 changes only the same lead 7–12 targets at 0%, +10%, or +25% and uses the existing tolerance. Signed mean forecast error is `mean(forecast − scoring target)` in MW. Positive values indicate overforecasting. AutoETS diagnosis uses paired errors on the 168 affected-window rows, with clean and stressed signed errors, MAE, and row-level absolute-error movement. This diagnosis takes place after fitting and does not set model parameters.

## Measured AutoETS diagnosis

On the pinned benchmark AutoETS overforecast all 168 clean lead 7–12 targets. Raising those targets moves many of them closer to the fixed forecasts.

| Outcome shock | Affected-lead MAE (MW) | Affected-lead signed error (MW) | Rows with lower absolute error vs. clean |
| --- | ---: | ---: | ---: |
| 0% | 3,748.80 | +3,748.80 | 0 of 168 |
| +10% | 2,477.04 | +2,476.49 | 168 of 168 |
| +25% | 1,051.63 | +568.03 | 162 of 168 |

## Verification and implementation files

All 39 regression tests passed. An uncached LightGBM repeat exactly reproduced the 672 clean rows and all three scenario outputs. Chrome verified the four models, the existing benchmark flows, and the signed-error and affected-lead displays.

- Backend. `backend/ghostforecast/{models,evaluation,lightgbm_model,diagnostics,comparison}.py`, `backend/pyproject.toml`, and `backend/tests/{test_model_comparison,test_lightgbm_model}.py`.
- Frontend. `frontend/src/api/{baseline,modelComparison}.ts` and `frontend/src/features/demo/{Dataset,Backtest,StressTest,ModelComparison}.tsx`.
- Benchmark command and documentation. `scripts/evaluate_model_benchmark.py`, `README.md`, and this protocol.
