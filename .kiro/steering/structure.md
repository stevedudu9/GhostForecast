---
inclusion: always
---

# Structure

- `backend/ghostforecast/` contains fixture validation, the model adapter, the chronological evaluator, and the API. `backend/tests/` covers the evaluator and HTTP contract.
- `frontend/src/api/` owns API request and response types. `frontend/src/features/demo/` owns Dataset, Backtest, and the chart. Keep the workspace navigation in `frontend/src/App.tsx`.
- `scripts/prepare_electricity.py` prepares the local CSV. Track the fixture manifest under `data/demo/` and ignore raw and prepared CSVs.
- Follow the [architecture](../../docs/ARCHITECTURE.md), [design system](../../docs/DESIGN_SYSTEM.md), and [baseline spec](../specs/baseline-forecasting/requirements.md). Use the workspace commands in the [README](../../README.md).
