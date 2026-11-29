# Outcome shock tasks

- [x] 1. Review the completed baseline independently and freeze the scenario protocol before computing final scenario scores. _Requirements R1–R2_
- [x] 2. Implement immutable target simulation, matched metrics, and FastAPI validation. Write the statistical and API regression tests. _Requirements R1–R3.1_
- [x] 3. Add the Stress test screen with the severity form, comparison, plot, and evidence table. _Requirements R3.2–R3.3_
- [x] 4. Run all regression tests and verify the baseline and shock interactions in Chrome. Report computed results and remaining caveats. _Requirements R1–R3_

## Verification

- All 29 Pytest cases, fixture SHA-256 validation, Python dependency checks, and the TypeScript/Vite build passed.
- Independent Decimal calculations agreed with the API for all three presets on all 672 score keys. Tests covered zero-shock equality, zero clean MAE, unchanged forecasts and observations, the exact tolerance boundary, and byte-identical repeated API responses.
- Chrome verified the existing baseline flow, the Stress test prerequisite and all three presets, a real invalid-fixture response and retry in an isolated copy, exact chart values, fold persistence, and layout at 390 and 320 CSS pixels.

## Changed files for this slice

- `README.md` and `.kiro/specs/outcome-shock/{requirements,design,tasks}.md`.
- `backend/ghostforecast/{api,scenarios}.py` and `backend/tests/test_outcome_shock.py`.
- `frontend/src/{App.tsx,styles.css}`, `frontend/src/api/{baseline,outcomeShock}.ts`, and `frontend/src/features/demo/{Backtest.tsx,FoldPicker.tsx,ForecastChart.tsx,StressTest.tsx,format.ts}`.

Codex authored the spec and implemented and verified this slice. The local Kiro CLI was version-checked.
