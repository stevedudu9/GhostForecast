# GhostForecast

**Break your forecasts before reality does.**

GhostForecast is a forecast reliability lab for analysts who need to know how their forecasts behave when demand jumps or recent measurements disappear. It backtests four models, tests controlled disruptions, and makes every comparison inspectable down to one fold and one forecast lead.

The [hosted electricity demo](https://ghostforecast-demo.onrender.com/) runs a previously published build. The Docker quickstart below runs the release in this checkout. No account or API key is needed for the demo.

![GhostForecast guided backtest showing model controls, MAE and a forecast chart](docs/images/backtest.png)

## Take the guided demo

1. **Dataset** — Review the pinned New England demand series and select **Start guided demo**.
2. **Backtest** — Compare weekly Seasonal Naive, AutoETS, AutoARIMA and LightGBM. Pick a daily fold to see observed and forecast demand.
3. **Stress test** — Run the +25% outcome shock. Compare the clean and stressed errors, then switch to a historical outage to see how losing inputs changes forecasts.
4. **Survival matrix** — Compare presets and switch from MAE to coverage. Open a cell to inspect exact scored values.
5. **Investigator** — Choose a question or recommendation priority and follow the evidence links. The default uses deterministic statistical rules.
6. **Scenario explorer** — Try “Increase targets by 15% on leads 7–12.” Review the structured preview and confirm before scoring.

![Mobile stress test showing severity, affected forecast leads, and the scoring target](docs/images/stress-mobile.png)

| Mode | Data and execution |
| --- | --- |
| Precomputed demo | A verified New England demand benchmark. Reads saved forecasts and intervals with no model fitting. |
| Scenario Explorer | Scores confirmed exploratory shocks on saved forecasts. The live profile also supports historical-input outage refits. Exploratory results have their own matrix and Investigator. |
| Live CSV analysis | The optional combined Docker profile fits Seasonal Naive and LightGBM on a bounded hourly CSV. See [input requirements and privacy](docs/CUSTOM_ANALYSIS.md). |

## Verified electricity benchmark

The final evaluation scores 28 daily UTC origins and 24 forecast leads per origin, or 672 targets per model and scenario.

| Finding | Evidence |
| --- | --- |
| **AutoARIMA led clean accuracy**, with 707.02 MW MAE. In the recent six-hour input outage it reached 2,026.76 MW MAE, and empirical coverage fell from 86.16% to 38.39%. | [Clean evidence](https://ghostforecast-demo.onrender.com/#survival?model=auto_arima&scenario=clean) · [Outage evidence](https://ghostforecast-demo.onrender.com/#survival?model=auto_arima&scenario=outage_recent_6h&metric=coverage) |
| **AutoETS improved 27.01% from its own clean MAE** under the +25% outcome shock. Its stressed MAE was still 1,822.39 MW, compared with AutoARIMA’s 1,401.23 MW. | [AutoETS evidence](https://ghostforecast-demo.onrender.com/#survival?model=auto_ets&scenario=outcome_25) · [AutoARIMA evidence](https://ghostforecast-demo.onrender.com/#survival?model=auto_arima&scenario=outcome_25) |
| **LightGBM had the lowest worst-case MAE** of the four models across five frozen nonzero presets, at 1,711.61 MW. | [Worst-case cell](https://ghostforecast-demo.onrender.com/#survival?model=lightgbm&scenario=outage_recent_6h) |

Values above are rounded from the checked-in [verified archive](release/demo-v1.zip). They describe this benchmark and these perturbations.

## Run locally

Use Docker with Compose v2. From the repository root, set the digest from the checked-in release checksum.

```powershell
$env:DEMO_BUNDLE_SHA256 = (Get-Content release/demo-v1.sha256 -Raw).Trim()
docker compose up --build -d --wait
```

```bash
export DEMO_BUNDLE_SHA256="$(tr -d '\r\n' < release/demo-v1.sha256)"
docker compose up --build -d --wait
```

Open [localhost:8080](http://127.0.0.1:8080/) and select **Start guided demo**. Health is at [`/api/health`](http://127.0.0.1:8080/api/health). Run `docker compose down` when finished. To run the combined profile, use `docker compose -f compose.live.yaml up --build -d --wait` with the same digest and stop the default profile first. [Deployment and rollback](docs/DEPLOYMENT.md)

For source development on Windows, use Python 3.12 and Node 24. Install the development and forecasting extras in a local virtual environment.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -c backend/requirements-win-py312.txt -e './backend[dev,forecast]'
npm.cmd ci --prefix frontend
```

Run the following in separate terminals from the repository root. Open [Vite](http://127.0.0.1:5173/). The development server can fit missing local benchmark artifacts. To see the complete saved benchmark immediately, use Docker. [Fixture preparation and benchmark commands](docs/DEPLOYMENT.md#prepare-or-obtain-the-release-bundle)

```powershell
.\.venv\Scripts\python.exe -m uvicorn ghostforecast.api:app --host 127.0.0.1 --port 8000 --reload
npm.cmd run dev --prefix frontend
```

```powershell
.\.venv\Scripts\python.exe -m pytest backend deployment/tests
npm.cmd run build --prefix frontend
```

## Architecture

```text
Pinned EIA-930 observations
  → chronological fits and earlier interval calibration
  → verified benchmark archive
  → Python ASGI API and deterministic Investigator
  → React + TypeScript evidence views and Plotly charts

Confirmed scenario → validated schema → scoring on saved forecasts
Optional live service → session-isolated CSV job → bounded fit and scoring
```

FastAPI supports development and live requests. The lightweight production demo uses Starlette and Uvicorn without estimator dependencies. The shared statistical contracts keep outcome shocks and input outages distinct. [Architecture](docs/ARCHITECTURE.md) · [Scenario Explorer schema](docs/SCENARIO_EXPLORER.md) · [Investigator](docs/INVESTIGATOR.md)

## Methodology and limitations

- **MAE** is the mean size of the forecast error, in original units. **Degradation** is its percentage change from the same model’s clean MAE, with a 25% deterioration tolerance.
- **Coverage** is the observed fraction of targets inside predicted intervals. **Winkler score** penalizes interval width and misses. Read both at the same nominal coverage and on matched targets.
- The rolling-origin fits use data available before each issue. Intervals calibrate on separate earlier residuals. The benchmark uses a retrospective EIA-930 snapshot with an assumed one-hour publication lag. Historical revisions may be present.
- Outcome shocks alter only the evaluation targets in the selected window. Historical outages alter only available inputs and refit before scoring on unchanged observations. Time dependence and shifts weaken conformal guarantees. These stress tests provide conditional evidence without estimating real-world event probabilities or causal effects.

Data source: U.S. Energy Information Administration, Hourly Electric Grid Monitor, Form EIA-930 July–December 2024 Balance CSV, retrieved 29 November 2026. [Dataset provenance](data/demo/electricity_isne_hourly_v1.json) · [Statistical protocol](docs/STATISTICAL_METHODS.md)

## Attribution and submission

GhostForecast is Steve’s solo project for Kiroween 2026’s Frankenstein category. Codex implemented and verified the work recorded here, including the tracked specs and steering. The presence of those files does not establish Kiro usage. The Investigator is deterministic, and the optional provider interfaces ship without an active LLM integration.

[Submission readiness](docs/SUBMISSION.md) · [Design system](docs/DESIGN_SYSTEM.md) · [MIT license](LICENSE)

## Vulnerability search (Kiro milestone)

Navigate to **Vulnerability** to scan a parameter grid of outcome-shock magnitudes and lead windows against all four saved models. The search scores every cell, identifies the smallest tested shock that exceeds each model's deterioration tolerance (stressed MAE > 1.25 × clean MAE), and flags non-monotone profiles.

Verified results on the pinned EIA-930 benchmark (default grid: 7 severities × 5 windows = 35 cells per model):

| Model | Clean MAE (MW) | Smallest tested breach | Worst stressed MAE (MW) | Worst degradation |
|---|---|---|---|---|
| Seasonal Naive | 1,062.75 | 5% at leads 1–24 | 4,708.47 at 30% leads 1–24 | +343.05% |
| AutoETS | 2,496.69 | No breach in grid | 3,001.82 at 30% leads 19–24 | +20.23% |
| AutoARIMA | 707.02 | 5% at leads 1–24 | 4,364.07 at 30% leads 1–24 | +517.25% |
| LightGBM | 715.48 | 5% at leads 1–24 | 4,490.43 at 30% leads 1–24 | +527.61% |

The frozen benchmark preset (+10%, leads 7–12) reproduces its original results exactly for all four models (diff = 0.00e+00). No monotone violations in the default grid. All results are empirical sensitivity under a specified simulation — no causal or probabilistic claims.

Coverage: all four models show a coverage deficit at severity ≥ 5% for the full 1–24 window. At severity 30% leads 1–24, empirical coverage falls below 10% for Seasonal Naive (4.0%), AutoARIMA (5.5%), and LightGBM (2.8%). AutoETS retains higher coverage (72.8%) due to its systematic overforecast pattern on leads 7–12.

**Search execution time** (default grid, 4 models, with intervals): ~6.5 s mean on this machine. **Peak memory delta**: ~3 MB. The search is synchronous and stateless; it rescores saved artifacts without fitting.

Kiro authored this feature. The release candidate at `3b9edb4` was developed by Codex.
