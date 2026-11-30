---
inclusion: always
---

# Technology and statistical rules

Use the existing React, Vite, TypeScript, Tailwind, Plotly, FastAPI, StatsForecast, Pytest, and Hypothesis stack. Keep the browser on the relative `/api` path. Keep forecasts, splits, and metrics in Python. Use the pinned local fixture and its checked-in provenance with no database or authentication.

Use chronological origins, slice model inputs at the configured publication cutoff, and join held-out labels after forecasting. Include Seasonal Naive in model comparisons. Treat the EIA extract as a retrospective snapshot with an assumed one-hour publication lag. Follow the [statistical specification](../../docs/STATISTICAL_METHODS.md) for alignment, metrics, and tests. Keep raw data, secrets, and local run artifacts outside Git. Track only the verified demo archive and its checksum for the hosted build.
