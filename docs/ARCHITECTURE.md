# Architecture

## Deployment shape

The React/TypeScript app uses relative API paths. In development, Vite proxies `/api` to the local FastAPI process at `http://127.0.0.1:8000`. Python owns data preparation, rolling splits, forecast generation, scoring and run metadata. The frontend uses Tailwind CSS and Plotly.

Both production profiles serve the same verified electricity archive on the frontend's origin. The default demo-only target omits fitting packages. The explicit live target mounts the custom API and starts an isolated child process only for a submitted job. [Production operation and settings](DEPLOYMENT.md)

The offline shared adapter adds a fifth model, Amazon Chronos-Bolt Small. Its pinned CPU pipeline loads lazily in the local benchmark process. The evaluator supplies cutoff-sliced history, and the existing calibration and outage engines use the same adapter. Both Docker profiles receive its verified point forecasts and conformal records through release schema 2. Neither image includes the Chronos pipeline, PyTorch, Transformers or model weights. Scenario Explorer and Vulnerability search rescore saved points in the public profile. Live CSV model selection remains Seasonal Naive and LightGBM. [Chronos protocol and provenance](CHRONOS.md)

The scenario compiler translates one instruction into a validated data object. A server-signed preview binds that object to the evidence reference. After confirmation, the lightweight server rescores verified saved forecasts, or the live worker uses its existing limits to handle a CSV scenario. Both return separate matrix and Investigator evidence. [Scenario schema and execution](SCENARIO_EXPLORER.md)

```text
EIA download → local prepare/validate command → hourly CSV + provenance
  → chronological evaluator → StatsForecast SeasonalNaive → MAE and fold points
  → FastAPI JSON → React result, fold selector, and Plotly chart
```

## Proposed repository structure

Create implementation folders as Kiro reaches the corresponding milestones.

```text
GhostForecast/
├── README.md
├── AGENTS.md
├── .gitignore
├── docs/                      # PRD, architecture, methods, roadmap
├── frontend/
│   ├── package.json           # Commit the npm lockfile alongside this
│   ├── vite.config.ts
│   └── src/
│       ├── App.tsx
│       ├── api/               # Fetch wrapper and response types
│       └── features/demo/     # Result, fold selector, Plotly chart
├── backend/
│   ├── pyproject.toml         # Dependencies and test configuration
│   ├── ghostforecast/
│   │   ├── api.py             # App, response schemas, error mapping
│   │   ├── data.py            # Fixture and manifest validation
│   │   ├── evaluation.py      # Fold scheduling, alignment, scoring
│   │   └── models.py          # Seasonal Naive adapter, then challengers
│   └── tests/                 # Pytest, Hypothesis, and API integration
├── scripts/                    # Fixture preparation entry point
└── data/
    ├── raw/                    # Ignored source download
    └── demo/                   # Ignored local fixture, tracked provenance once pinned
```

Add `scenarios.py`, `calibration.py`, and `investigator.py` when their functions are needed. Keep the evaluator callable independently of FastAPI. Give the forecasting adapter only the fold's available history and required dates or forecast steps. Join predictions to scoring outcomes in the evaluator after forecasting. Derive any survival matrix from the same typed result records used by the API and chart.

`GET /api/v1/demo/survival` returns the matrix and robustness summaries. `GET /api/v1/demo/survival/{model_id}/{scenario_id}` returns the matching typed run and Seasonal Naive evidence. Both validate the pinned fixture and inspect saved artifacts without acquiring model fit locks. Missing, unreadable and known failed results have explicit cell states. Fit failures stay visible for the lifetime of the API process. Successful results persist in the local benchmark cache.

`calibration.py` saves the earlier clean rolling-fit rows and derived lead radii under a separate run identity. `intervals.py` scores each saved point run against its scenario target. The matrix includes interval metrics and `GET /api/v1/demo/survival/{model_id}/{scenario_id}/intervals` supplies fold bounds and calibration provenance. These reads leave fitting to the local calibration command and keep point results usable when intervals are unavailable.

`GET /api/v1/demo/investigator` runs a read-only statistical audit of those same results. FastAPI reads the local caches. The production server reads the verified bundled responses. Both call the same standard-library evidence engine, which validates optional provider selections and keeps computed claims outside the fitting and scoring paths. [Investigator contracts](INVESTIGATOR.md)

The development CSV service has its own FastAPI entry point and loopback port. The combined production entry point mounts that service with an exact-origin policy on the main server. Both admit a single isolated worker and serve progress and results through an in-memory job capability. The separate hourly protocol reuses the shared statistical and Investigator logic. [Custom analysis](CUSTOM_ANALYSIS.md)

## Electricity fixture

1. Download the official EIA-930 **Balance** CSV for **July–December 2024** from the Hourly Electric Grid Monitor under **Download Data → Six-Month Files**. Select the ISO New England balancing authority (`ISNE`), the hour-ending UTC field, and actual demand. Verify the delivered headers and unit before pinning the extraction. The EIA publishes hourly integrated values and distinguishes actual demand from day-ahead demand forecasts. [EIA-930 format and downloads](https://www.eia.gov/electricity/930-content/about.html)
2. Normalize to `timestamp_utc,demand_mw` with ISO 8601 UTC timestamps and numeric MW, preserving the hour-ending interpretation. Select the fixed inclusive interval `2024-07-08T00:00:00Z` through `2024-12-23T00:00:00Z`. Require 4,033 distinct, increasing hourly timestamps after sorting and finite positive demand. Fail with the first offending timestamp and prepare an explicit decision if the proposed range has gaps. Leave missing clean outcomes out of any imputation path.
3. Write `data/demo/electricity_isne_hourly_v1.csv` and a versioned provenance manifest once the data check passes. Record the EIA source and attribution, file name or URL, retrieval date, raw and prepared SHA-256, column mapping, date bounds, row count, and preparation version. Check attribution and reuse before redistributing a snapshot. [EIA copyright and reuse](https://www.eia.gov/about/copyrights_reuse.php)
4. Ship a repo-local preparation command and validate the fixture against its manifest at load time. The application makes no live download. Keep raw and prepared data local by default. Synthetic test fixtures may verify the code path and must carry their own identity.

The selected interval has been validated against the official CSV. The preparer reads the raw `Demand (MW)` column for `ISNE`, excluding the separate forecast, imputed, and adjusted columns. It validates 4,033 continuous hour endings, positive finite demand, and both hashes. See the [provenance manifest](../data/demo/electricity_isne_hourly_v1.json) for the exact revision and [README](../README.md#electricity-demo-data) for preparation commands. The backtest uses a one-hour availability assumption and is labeled retrospective. A benchmark of actual historical decision-time availability would require point-in-time vintages. See the [timing contract](STATISTICAL_METHODS.md#data-availability-and-origins).

## First API contract

The next implementation milestone will add `GET /api/v1/demo/baseline` to execute or serve a previously computed copy of the fixed read-only run. Use a synchronous FastAPI handler for the initial CPU work. Measure cold latency before adding caching. If caching helps, cache only successful results in process, keyed by verified fixture hash and resolved evaluation configuration, including a method or build version. Keep the browser responsive with a loading state.

| Response field | Contents |
| --- | --- |
| `schema_version`, `run_id` | Contract version and stable identity for the dataset digest, resolved settings, method version, and dependency versions |
| `dataset` | `id`, `sha256`, `source_url`, `retrieved_at`, and `unit` (`MW`) |
| `config` | `model_id` (`seasonal_naive`), `season_hours` (`168`), `horizon_hours` (`24`), `step_hours` (`24`), `availability_lag_hours` (`1`), and `seed` (`42`) |
| `summary` | `mae_mw`, `score_count`, and `fold_count` |
| `folds[]` | `issue_at`, `train_end_at`, `mae_mw`, and `points[]` containing `lead_hour`, `target_at`, `actual_mw`, and `forecast_mw` |

Use chronological arrays and ISO 8601 UTC strings. Require finite JSON numbers for valid results. Return `503` with a stable error code such as `DEMO_DATA_MISSING` or `DEMO_DATA_INVALID` and a brief remediation message for fixture failures. Map unexpected failures to a generic `500`, with details only in local logs. Test the contract with FastAPI's test client and verify that the browser renders the returned MAE, dates, and series.

## Later run contract

- Represent the clean control and each scenario with explicit structured parameters, severity, eligibility window, data hash, and named mode (`outcome_shock` or `historical_input_corruption`). Use `(model, scenario, issue_at, lead_hour)` to identify scored rows. Keep observed and simulated scoring outcomes distinct.
- Start with bounded preset runs. If challengers make live requests too slow, compute a versioned local demonstration artifact from the pinned data and configuration and serve the same schema. Include run metadata and generate the artifact via the real evaluator. Failure in one model must remain visible in that model's row or matrix cell.
- Pass the investigator an evidence object with stable IDs pointing to run, model, scenario, metrics, sample counts, and warnings. Use a deterministic summary first. An optional approved LLM can select from supported claim types and evidence IDs. Validate both and resolve numeric values on the server before rendering. Keep any provider credentials on the backend and fall back to the deterministic summary on errors.
