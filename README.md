# GhostForecast

**Break your forecasts before reality does.**

GhostForecast is a forecast reliability platform for a solo AWS Kiroween 2026 Frankenstein entry. It pairs chronological backtesting with controlled stress scenarios so a forecaster can see where a model's accuracy and uncertainty estimates deteriorate.

## Project status

The first feature runs **one electricity series → Seasonal Naive → rolling-origin evaluation → MAE → FastAPI → browser**. Open Dataset and choose **Run baseline**. Backtest opens with the pooled result and the latest daily fold. Then open **Stress test** to run an outcome shock on the scoring target or rerun forecasts under a historical input outage. See the [baseline spec](.kiro/specs/baseline-forecasting/requirements.md), [outcome shock spec](.kiro/specs/outcome-shock/design.md), and [historical outage spec](.kiro/specs/historical-outage/design.md).

## Local setup

From the `GhostForecast` root in PowerShell, install the project-local dependencies.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -c backend/requirements-win-py312.txt -e './backend[dev]'
npm.cmd ci --prefix frontend
```

Run the backend and frontend in separate terminals, both from the repository root.

```powershell
.\.venv\Scripts\python.exe -m uvicorn ghostforecast.api:app --host 127.0.0.1 --port 8000 --reload
npm.cmd run dev --prefix frontend
```

Open [the local app](http://127.0.0.1:5173). **Run baseline** loads Seasonal Naive through Vite and starts the challenger evaluations. `GET /api/health` checks backend liveness independently of the data. To change the API address, copy `frontend/.env.example` to `frontend/.env.local` and update `GHOSTFORECAST_API_TARGET`. The default setup binds both servers to loopback.

**Run stress test** scores the selected preset for all four models. Version 1 freezes the choices at 0%, +10%, and +25% on leads 7–12. Observations and forecasts stay fixed. The API returns separate simulated scoring targets and paired clean and stressed MAE. Signed mean error is forecast minus scoring target, in MW.

Backtest and Stress test compare Seasonal Naive, AutoETS, AutoARIMA, and LightGBM. The app uses the per-model routes under `/api/v1/demo/models/`, while the original Seasonal Naive routes remain available. Classical challenger fits can take several minutes. Generate the benchmark once from the pinned fixture before a live demo to reuse the recorded runtimes and computed forecasts from `artifacts/model-runs-v1/`.

```powershell
.\.venv\Scripts\python.exe scripts/evaluate_model_benchmark.py
.\.venv\Scripts\python.exe scripts/evaluate_model_benchmark.py --outage none --outage recent_6h --outage recent_24h --outage weekly_reference_24h
```

The [classical challenger settings](.kiro/specs/classical-models/design.md) and [LightGBM protocol](.kiro/specs/lightgbm/design.md) were frozen before evaluation. The command and API share a cache. An unavailable model remains visible with the failed issue and number of completed scores.

Open **Survival matrix** to inspect the saved four-model benchmark, the five nonzero presets and the two zero-stress controls. Choose a metric or open a cell for fold-level evidence and the matching Seasonal Naive comparison. The matrix and evidence endpoints only read saved forecast runs. Outcome shock scores can be derived immediately from saved clean forecasts. Use the benchmark commands above to prepare missing fits and refresh the matrix afterward. The two zero-stress controls appear in the grid and are excluded from robustness summaries.

Prepare the separate clean calibration fits with the command below. It caches calibration records locally and reports interval metrics from saved final forecasts. The first calibration for the classical models can take several minutes. Then choose **Show nominal 90% interval** on a forecast chart or **Empirical coverage** and **Mean Winkler score** in the survival matrix. The [calibration protocol](.kiro/specs/conformal/design.md) defines the earlier rolling origins, finite-sample rank and coverage limits.

```powershell
.\.venv\Scripts\python.exe scripts/calibrate_demo.py --report
```

Open **Investigator** to audit the saved benchmark by model, scenario, and recommendation priority. The deterministic summary links each finding to the matching Survival matrix evidence. See the [Investigator guide](docs/INVESTIGATOR.md) for the ranking rules and optional provider boundary.

Choose **Explore a custom scenario** to preview and confirm an outcome shock on saved forecasts. The live CSV workspace also supports recent input outages. Exploratory results have their own matrix and Investigator evidence. [Scenario examples and API](docs/SCENARIO_EXPLORER.md)

Run the checks from the repository root.

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest backend
npm.cmd run build --prefix frontend
```

The [handoff](docs/HANDOFF.md) records the verified versions and remaining work. Install `./backend[dev,forecast]` with the same constraints when verifying or implementing the optional forecasting stack.

## Production demo

The [deployment guide](docs/DEPLOYMENT.md) covers the verified release archive, clean Docker build, local startup, hosted settings and low-cost hosting options. The production container serves the compiled frontend and saved API responses without fitting models. Refresh the release archive when the verified benchmark artifacts change.

The [Render Free walkthrough](docs/DEPLOYMENT.md#deploy-on-render-free) uses the checked-in Blueprint and verified demo bundle. The hosted experience replays the pinned electricity benchmark.

## Custom analysis

The [local custom analysis guide](docs/CUSTOM_ANALYSIS.md) describes the opt-in CSV workflow, supported hourly format, chronological calibration and evaluation, and the separate constrained Docker service.

Use the [combined production profile](docs/DEPLOYMENT.md#combined-production-image) to serve the electricity demo, Investigator and live analysis together. The default Docker target remains the demo-only rollback.

## Electricity demo data

The local fixture is 4,033 continuous hour-ending UTC observations of ISO New England demand in MW. The preparer checks the source and fixture SHA-256 values in the [provenance manifest](data/demo/electricity_isne_hourly_v1.json). The raw and prepared CSVs are ignored by Git. From a fresh checkout, recreate the fixture and verify it with these commands.

```powershell
New-Item -ItemType Directory -Path data/raw -Force
curl.exe --fail --location 'https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/EIA930_BALANCE_2024_Jul_Dec.csv' --output data/raw/EIA930_BALANCE_2024_Jul_Dec.csv
python scripts/prepare_electricity.py
python scripts/prepare_electricity.py --check
```

Source attribution is U.S. Energy Information Administration, Hourly Electric Grid Monitor, Form EIA-930 July–December 2024 Balance CSV, retrieved 29 November 2026. If EIA revises the download, the preparer will reject its hash. Verify provenance before changing the pinned revision. The experiment models a one-hour release lag and uses a retrospective snapshot that can include later revisions. [EIA source documentation](https://www.eia.gov/electricity/930-content/about.html)

## Project documents

| File | What it covers |
| --- | --- |
| [AGENTS.md](AGENTS.md) | Implementation rules and handoff |
| [PRD](docs/PRD.md) | User workflow, release scope, and acceptance criteria |
| [Architecture](docs/ARCHITECTURE.md) | Repository layout, data contract, API, and component boundaries |
| [Statistical methods](docs/STATISTICAL_METHODS.md) | Backtest, stress protocols, intervals, and comparison rules |
| [Roadmap](docs/ROADMAP.md) | Implementation order, demo priorities, and open decisions |
| [UI and UX](docs/UI_UX.md) | Screen plans, visual system, and statistical review |
| [Kiro handoff](docs/HANDOFF.md) | Verification and first implementation tasks |

## Hackathon handoff

The published deadline is **4 December 2026, 2:00 p.m. PST** (**5 December, 6:00 a.m. MYT**). The submission calls for a working app, a public open-source GitHub repo with genuine `.kiro/` evidence, a public YouTube demo under three minutes, and a description of how Kiro was used. The owner controls publication, licensing, and any spending decisions. [Kiroween 2026 official rules](https://kiroween.devpost.com/rules)
