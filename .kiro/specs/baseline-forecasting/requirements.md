# Baseline forecasting requirements

## R1. Pinned electricity data

As a forecaster, I want the demo to identify its data and timing assumptions so I can interpret the reported score.

1. When the baseline is requested, the backend shall verify the pinned prepared CSV against its provenance and accept only complete, distinct hourly UTC records with finite positive MW values.
2. If the local prepared file is absent or invalid, the API shall return an actionable `503`. The browser shall show the preparation guidance and allow retry.
3. When a run loads, the browser shall identify the EIA-930 source, dataset vintage and digest, unit, and the assumed one-hour retrospective publication lag.

## R2. Chronological evaluation

As a forecaster, I want an honest weekly baseline for the next 24 hours of demand.

1. When evaluating a final daily issue `c`, the evaluator shall give the 168-hour Seasonal Naive adapter only observations through `c − 1h`, using at least eight weeks of expanding history.
2. For a lead `h` in 1–24, the evaluator shall score hour ending `c + h` using the prediction from `c + h − 168h`. The adapter forecasts from the last available input and the evaluator retains steps 2–25.
3. When the pinned final schedule runs, the evaluator shall score 28 UTC origins from 25 November through 22 December 2024 and produce 672 uniquely aligned scored points. It shall compute pooled MAE and each fold's MAE in MW from real rows.

## R3. API and browser

As a demo user, I want to run the baseline and examine the result in a browser.

1. When `GET /api/v1/demo/baseline` succeeds, it shall return the existing contract with a stable run identity, provenance, configuration, summary, and chronological folds.
2. When I run the baseline from Dataset, the app shall show loading before opening Backtest and select the latest fold. Changing folds shall update the chart, issue and cutoff times, fold MAE, and exact values without refitting.
3. The desktop view shall follow the supplied reference and the corrected design documentation. Include the fixed horizon, computed metric strip, distinct observed and forecast traces, keyboard-operable controls, and an accessible table. The narrower layout shall keep both implemented views reachable.
