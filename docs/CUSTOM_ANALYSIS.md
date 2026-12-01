# Local custom analysis

Custom analysis accepts one UTF-8 CSV and runs Seasonal Naive and LightGBM. This guide covers local development and the custom statistical protocol. The [combined production profile](DEPLOYMENT.md#combined-production-image) serves the same workflow and the verified demo from one Docker service. The public Render service uses the demo-only profile.

## Start a local session

From the repository root, start the isolated API with Docker Desktop's Linux engine.

```powershell
docker compose -f compose.custom.yaml up --build -d --wait
$env:GHOSTFORECAST_CUSTOM = '1'
npm.cmd run dev --prefix frontend
```

Open [the local app](http://127.0.0.1:5173). Choose **Dataset → Open custom analysis**, browse to the CSV, then choose the timestamp column, target column, and unit. The usual local electricity API can run separately at port 8000 if you also want the electricity screens. Stop the custom service with `docker compose -f compose.custom.yaml down`.

Use comma-delimited text with a header and consecutive hourly rows in chronological order. Timestamps must be hour-aligned once converted to UTC and include `Z` or an explicit offset. Targets must be decimal or scientific notation, finite, and within ±10¹². Duplicates, gaps, unsupported frequencies, invalid targets and insufficient history produce an error. Other columns are ignored. The analysis reads CSV fields as text and numbers. It does not evaluate spreadsheet formulas or export a spreadsheet.

| Setting | Accepted values | Default |
| --- | --- | --- |
| Seasonal period | 2–168 hours | 24 hours |
| Forecast horizon | 1–24 hours | 12 hours |
| Origin spacing | Horizon through 48 hours | 24 hours |
| Calibration folds | 9–12 | 10 |
| Final evaluation folds | 2–8 | 4 |

The workspace shows progress, cancellation and explicit validation or worker errors. Open a matrix cell for exact fold forecasts, bounds and scored targets. The worker's clean reference remains in memory for up to five minutes to support a confirmed exploratory scenario. Exploratory job results are discarded after receipt. Use **Clear dataset** or leave the workspace to discard the reference and release browser-held data. The session capability is held in memory and is never part of a URL. Restarting the local service removes all jobs and results. [Scenario compiler and evidence](SCENARIO_EXPLORER.md)

## Statistical protocol

`custom-hourly-v1` anchors the final fold schedule to the last complete horizon in the file. The origin at hour `c` trains through `c−1h` and scores `c+1h…c+horizon`. This one-hour publication lag is an assumption. For origin spacing `s` the last calibration issue is at least `max(s, horizon+2)` hours before the first final issue, allowing calibration labels to mature by the first final cutoff. All earlier calibration origins use the same spacing. Each calibration fit starts with at least 336 available rows and two seasonal cycles. The split is fixed before fitting. Earlier final rows may enter later fits once they reach the information cutoff. No final errors tune a model, threshold, or interval.

Seasonal Naive repeats the most recent available seasonal cycle and discards the first step at the issue. LightGBM fits a direct, lead-conditioned model to history available at each origin. It reuses the electricity benchmark's cutoff-anchored feature builder, target-lag availability mask, and deterministic single-threaded CPU settings with seed 42. The live protocol uses 40 boosting rounds and one historical pseudo-cutoff per six hours. A training row is included only when its target was available by the outer cutoff. LightGBM uses the fixed hourly features. The user-selected season applies to Seasonal Naive and the seasonal-reference stress preset.

| Scenario | Custom protocol |
| --- | --- |
| Clean | Score real observations. |
| +10% and +25% outcome shocks | Adjust only held-out leads 7–12. Clean forecasts and bounds stay fixed. Report unavailable if the horizon is shorter than 12 or any affected value is nonpositive. |
| Recent six-hour outage | Mask and explicitly forward-fill the last six available inputs from the preceding observation. Refit and score unchanged targets. |
| Seasonal-reference outage | Mask and forward-fill the exact input block that supplies the scored seasonal forecasts. Refit both models against unchanged targets. Requires a horizon shorter than the seasonal period. |

Calibration uses one absolute residual per earlier fold and lead. Use the one-based `ceil((n+1) × 0.9)` rank and freeze the clean radius for each lead. An outage can move the forecast and interval center, and an outcome shock changes the scoring target. Report pooled MAE, signed forecast error, relative change if defined, empirical coverage, width, and Winkler score. Match all eligible cells on the same scored keys. Failed fits and missing calibration produce explicit unavailable evidence. Coverage is empirical and the small chronological sample limits classical conformal guarantees. Stress scenarios are sensitivity tests.

Interpret a percentage outcome shock only where a proportional change is meaningful in the selected units.

## Resource and privacy boundary

The development custom API binds to loopback through a separate Docker service. Vite adds its proxy only when explicitly enabled. Both custom-service profiles accept at most 384 KiB of CSV, 768 KiB in the JSON envelope, 4,096 observations and 32 columns. The request reader has a five-second limit. One analysis runs at a time in a child process with a 45-second wall-clock deadline enforced independently of the model call. Cancellation terminates the child. At most four temporary job slots are held in memory and the same process serves job status and expiry. No CSV files, database, external model calls, or artifact writes are needed.

Compose limits the service to one CPU, 512 MiB RAM with no additional swap, and 32 process IDs, with a read-only root and non-root user. Use that launch path for enforced memory and CPU limits. The two-workload check measures these limits locally on Linux Docker and cannot establish Render Free capacity or availability. The hosted demo Blueprint can continue to run independently.

```powershell
.\.venv\Scripts\python.exe -m pytest backend deployment/tests
npm.cmd run build --prefix frontend
Get-Content -Raw scripts/check_custom_mode.py | docker compose -f compose.custom.yaml exec -T custom-analysis python -
```

The script generates two distinct synthetic hourly series and runs both models through the local HTTP API. The second run exercises the maximum row count, horizon, origin spacing and fold counts. It reports scored metrics, job duration and container counters. Codex implemented and verified this workflow.

| Linux Docker verification workload | Wall time | CPU consumed | Container peak memory |
| --- | ---: | ---: | ---: |
| 816 hourly package counts, default schedule | 1.80 s | 1.73 CPU-s | 105 MiB |
| 4,096 hourly temperatures, maximum schedule | 6.06 s | 6.02 CPU-s | 160 MiB |

These are local sequential smoke measurements from the kernel's container counters. They include the worker, API and smoke client. Memory peak is cumulative over that container's lifetime.

| Synthetic series | Model | Clean MAE | Worst available stressed MAE | Clean empirical coverage |
| --- | --- | ---: | ---: | ---: |
| Packages | Seasonal Naive | 6.8062 packages | 30.6764 packages · seasonal-reference outage | 95.83% |
| Packages | LightGBM | 4.1088 packages | 29.1951 packages · +25% outcome shock | 97.92% |
| Temperature | Seasonal Naive | 0.2773 °C | 5.7847 °C · seasonal-reference outage | 98.44% |
| Temperature | LightGBM | 1.0332 °C | 5.5882 °C · seasonal-reference outage | 89.58% |

Both temperature shock presets were unavailable because affected targets were nonpositive. Both historical outage presets produced point and interval results.

## Changed files

- **Custom backend.** `backend/ghostforecast/custom_input.py`, `custom_analysis.py`, `custom_api.py`, and `custom_jobs.py`.
- **Shared backend.** `backend/ghostforecast/statistical.py`, `calibration.py`, `intervals.py`, `investigator.py`, `lightgbm_model.py`, `outages.py`, and `scenarios.py`.
- **Verification.** `backend/tests/test_custom_analysis.py`, `deployment/tests/test_release.py`, and `scripts/check_custom_mode.py`.
- **Local service.** `Dockerfile.custom`, `Dockerfile.custom.dockerignore`, `compose.custom.yaml`, and `deployment/custom-requirements.txt`.
- **Frontend.** `frontend/.env.example`, `frontend/vite.config.ts`, `frontend/src/App.tsx`, `frontend/src/api/custom.ts`, `frontend/src/features/demo/Dataset.tsx`, and `frontend/src/features/custom/CustomAnalysis.tsx`, `CustomResults.tsx`, and `custom.css`.
- **Documentation.** `README.md`, `docs/ARCHITECTURE.md`, `docs/CUSTOM_ANALYSIS.md`, `docs/DEPLOYMENT.md`, `docs/STATISTICAL_METHODS.md`, and `docs/UI_UX.md`.
