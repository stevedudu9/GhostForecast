# GhostForecast

**Break your forecasts before reality does.**

GhostForecast is a forecast reliability lab for analysts who need to know how their forecasts behave when demand jumps or recent measurements disappear. The five-model release tests controlled disruptions and makes every comparison inspectable down to one fold and one forecast lead.

The electricity demo uses saved forecasts, including the results from Amazon Chronos-Bolt Small. Vulnerability search recomputes scores against that evidence. No account or API key is needed. The Docker quickstart reproduces the five-model release locally.

**[Try the live demo](https://ghostforecast-demo.onrender.com/)** · **[Get the 2:53 walkthrough and subtitles](https://github.com/stevedudu9/GhostForecast/releases/tag/v1.0.0)**

[![GhostForecast demo thumbnail showing interval coverage falling from 82.59% to 40.77% during a six-hour outage](docs/images/demo-thumbnail.png)](https://github.com/stevedudu9/GhostForecast/releases/tag/v1.0.0)

## Take the guided demo

1. **Dataset** — Review the pinned New England demand series and select **Start guided demo**.
2. **Backtest** — Compare weekly Seasonal Naive, AutoETS, AutoARIMA, LightGBM and Amazon Chronos-Bolt Small. Pick a daily fold to see observed and forecast demand.
3. **Stress test** — Run the +25% outcome shock. Compare the clean and stressed errors, then switch to a historical outage to see how losing inputs changes forecasts.
4. **Survival matrix** — Compare presets and switch from MAE to coverage. Open a cell to inspect exact scored values.
5. **Investigator** — Choose a question or recommendation priority and follow the evidence links. The default uses deterministic statistical rules.
6. **Scenario explorer** — Try “Increase targets by 15% on leads 7–12.” Review the structured preview and confirm before scoring.

![Chronos-Bolt Backtest with pooled MAE, the selected UTC fold and calibrated intervals](docs/images/chronos-backtest.png)

![Mobile vulnerability evidence showing the selected Chronos-Bolt search cell and its computed scores](docs/images/chronos-search-mobile.png)

| Mode | Data and execution |
| --- | --- |
| Precomputed demo | A verified New England demand benchmark. Reads saved forecasts and intervals with no model fitting. |
| Scenario Explorer | Scores confirmed exploratory shocks on saved forecasts. The live profile also supports historical-input outage refits. Exploratory results have their own matrix and Investigator. |
| Live CSV analysis | The optional combined Docker profile fits Seasonal Naive and LightGBM on a bounded hourly CSV. See [input requirements and privacy](docs/CUSTOM_ANALYSIS.md). |

## Verified electricity benchmark

The final evaluation scores 28 daily UTC origins and 24 forecast leads per origin, or 672 targets per model and scenario.

| Finding | Evidence |
| --- | --- |
| **Chronos-Bolt Small led clean MAE**, at 676.44 MW, and had the lowest worst-case MAE across the five nonzero presets, at 1,611.04 MW. | [Clean evidence](http://127.0.0.1:8080/#survival?model=chronos_bolt&scenario=clean) · [Six-hour outage](http://127.0.0.1:8080/#survival?model=chronos_bolt&scenario=outage_recent_6h&metric=coverage) |
| **Chronos-Bolt coverage fell from 82.59% clean to 40.77% in the six-hour outage**, against a nominal 90%. | [Clean coverage](http://127.0.0.1:8080/#survival?model=chronos_bolt&scenario=clean&metric=coverage) · [Outage coverage](http://127.0.0.1:8080/#survival?model=chronos_bolt&scenario=outage_recent_6h&metric=coverage) |
| **AutoETS improved 27.01% from its own clean MAE** under the +25% outcome shock. Its stressed MAE was 1,822.39 MW, compared with Chronos-Bolt’s 1,356.94 MW. | [AutoETS evidence](http://127.0.0.1:8080/#survival?model=auto_ets&scenario=outcome_25) · [Chronos-Bolt evidence](http://127.0.0.1:8080/#survival?model=chronos_bolt&scenario=outcome_25) |

Values above are rounded from the checked-in archive. The evidence links in the table open the five-model Docker demo on localhost. The comparison is retrospective and the Chronos pretraining overlap is unknown. [Five-model methods, results and reproduction](docs/CHRONOS.md) · [Verified archive](release/demo-v1.zip)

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

Run the following in separate terminals from the repository root. Restore the fixture first using the deployment guide. The development server can generate missing records with the optional Chronos dependencies and checkpoint. Docker opens the full saved benchmark directly. [Local Vite app](http://127.0.0.1:5173/) · [Fixture preparation](docs/DEPLOYMENT.md#prepare-or-obtain-the-release-bundle)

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
- Outcome shocks alter only the evaluation targets in the selected window. Historical outages alter only available inputs and regenerate forecasts before scoring on unchanged observations. Time dependence and shifts weaken conformal guarantees. These stress tests provide conditional evidence without estimating real-world event probabilities or causal effects.

Data source: U.S. Energy Information Administration, Hourly Electric Grid Monitor, Form EIA-930 July–December 2024 Balance CSV, retrieved 29 November 2026. [Dataset provenance](data/demo/electricity_isne_hourly_v1.json) · [Statistical protocol](docs/STATISTICAL_METHODS.md)

## Attribution and submission

GhostForecast is Steve’s solo project for Kiroween 2026’s Frankenstein category. Codex developed the original application, the production integration and this Chronos adapter. Kiro designed and implemented automated vulnerability search and its tests and integrations in commit `432664d`. The Investigator runs deterministically with no configured LLM provider. [Kiro specification](.kiro/specs/vulnerability-search/requirements.md) · [Kiro implementation record](.kiro/specs/vulnerability-search/tasks.md)

[Submission readiness](docs/SUBMISSION.md) · [Design system](docs/DESIGN_SYSTEM.md) · [MIT license](LICENSE)

## Vulnerability search (Kiro milestone)

Open **Vulnerability** in either Docker profile to scan 175 cells across five saved models with the default grid. The search rescores archived forecasts and interval bounds, identifies the smallest tested shock that exceeds each model’s deterioration tolerance, and flags non-monotone profiles. Choose **Open in Investigator** to inspect the findings and follow their links back to exact search cells or frozen preset evidence.

Verified results on the pinned EIA-930 benchmark (default grid: 7 severities × 5 windows = 35 cells per model):

| Model | Clean MAE (MW) | Smallest tested breach | Worst stressed MAE (MW) | Worst degradation |
|---|---|---|---|---|
| Seasonal Naive | 1,062.75 | 5% at leads 1–24 | 4,708.47 at 30% leads 1–24 | +343.05% |
| AutoETS | 2,496.69 | No breach in grid | 3,001.82 at 30% leads 19–24 | +20.23% |
| AutoARIMA | 707.02 | 5% at leads 1–24 | 4,364.07 at 30% leads 1–24 | +517.25% |
| LightGBM | 715.48 | 5% at leads 1–24 | 4,490.43 at 30% leads 1–24 | +527.61% |
| Chronos-Bolt Small | 676.44 | 5% at leads 1–24 | 4,370.39 at 30% leads 1–24 | +546.08% |

All 15 frozen preset cells across the five models reproduce archived MAE, coverage and mean Winkler scores exactly.

All five models had a coverage shortfall at 5% in at least one window, the smallest nonzero severity tested. At 30% across all leads, observed coverage was 4.02% for Seasonal Naive, 72.77% for AutoETS, 5.51% for AutoARIMA, 2.83% for LightGBM and 3.27% for Chronos-Bolt Small. These are empirical sensitivity results under the specified simulations.

[Production performance and limits](docs/DEPLOYMENT.md#vulnerability-search-in-production) · [Release security review](docs/RELEASE_SECURITY.md)
