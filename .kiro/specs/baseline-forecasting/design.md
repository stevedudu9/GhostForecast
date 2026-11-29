# Baseline forecasting design

```text
Prepared EIA CSV + provenance → validated hourly observations
→ daily issue and available history → StatsForecast SeasonalNaive
→ forecast steps 2–25 and matched observed labels → MAE and typed run
→ FastAPI JSON → Dataset and Backtest → Plotly and exact values
```

`data.py` reads the pinned bytes and validates the digest, schema, bounds, row count, hourly grid, and finite positive demand before evaluation. The existing CLI remains the preparation path. `models.py` accepts a history array, season length, and number of forecast steps. `evaluation.py` owns the final schedule, the cutoff, the scoring join and pooled aggregation. The backend constructs a deterministic run ID from the dataset digest, resolved configuration, origin schedule, and method versions.

`api.py` exposes the read-only baseline route while retaining the health endpoint. FastAPI serializes the typed result. Missing prepared data returns `DEMO_DATA_MISSING`; an invalid fixture or manifest returns `DEMO_DATA_INVALID`. Both responses use `503`. The first implementation computes the bounded baseline per request.

The client loads the baseline only when requested. It keeps one successful result and selects folds locally. Backtest shows the pooled MAE, score count, evaluation period, and per-fold details. The observed series is pale and solid, the forecast is teal and dashed, and the issue line marks the left boundary. The accompanying data table exposes all 24 targets. Use UTC timestamp formatting and identify the retrospective lag assumption in Dataset and Backtest.

Verify the adapter against hand-calculated and pinned observations, use Hypothesis to mutate rows beyond a fixed cutoff, test failure and success responses, and verify the actual browser through Vite. The UI uses server-derived numbers and the pinned preset. The [architecture](../../../docs/ARCHITECTURE.md), [statistical methods](../../../docs/STATISTICAL_METHODS.md), and [corrected UI reference](../../../docs/UI_UX.md#mockup-corrections) are the underlying contracts.
