# Baseline forecasting tasks

- [x] 1. Establish workspace steering and verify the EIA fixture and provenance. _Requirements R1.1, R1.3_
- [x] 2. Implement and test validation, Seasonal Naive, chronological folds, and pooled MAE. _Requirements R1.1, R2.1–R2.3_
- [x] 3. Expose and test the baseline API and fixture errors. _Requirements R1.2, R3.1_
- [x] 4. Connect Dataset and render Backtest with Plotly, UTC fold controls, and exact values. _Requirements R1.2–R1.3, R3.2–R3.3_
- [x] 5. Run the full statistical and software checks, verify the browser, and report the computed results. _Requirements R1–R3_

## Verification

- The fixture preparer reproduced the pinned digest and 4,033 contiguous hourly rows.
- Pytest passed all 12 cases, including the independent weekly reference for all 672 predictions and the 25-example Hypothesis cutoff property. Python dependency and frontend build checks passed.
- Headless Chrome verified the live API through Vite, an actual missing-fixture response and retry in an isolated copy, the plotted and tabular values, keyboard activation of fold and legend controls, and the mobile layout at 390 and 320 CSS px.

## Implementation files

- Project setup and spec. `README.md`, `.kiro/steering/{product,structure,tech}.md`, and this spec's `requirements.md`, `design.md`, and `tasks.md`.
- Backend. `backend/pyproject.toml`, `backend/ghostforecast/{api,data,evaluation,models}.py`, and `backend/tests/{test_baseline_api,test_evaluation}.py`.
- Frontend. `frontend/{package,package-lock}.json`, `frontend/src/{App.tsx,main.tsx,styles.css,plotly.d.ts}`, `frontend/src/api/baseline.ts`, and `frontend/src/features/demo/{Backtest.tsx,Dataset.tsx,ForecastChart.tsx,format.ts}`.
