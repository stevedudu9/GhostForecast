# Kiro handoff

Open `GhostForecast` as the project root. The local `main` checkpoint includes the development scaffold, verified data provenance, and planning documents. Use [README](../README.md#local-setup) to start both loopback servers. Codex checked `kiro-cli --version`; the implementation session and its Kiro evidence start with Kiro.

## Verified on Windows x64

| Area | Versions and checks |
| --- | --- |
| Toolchain | Python 3.12.10, pip 25.0.1, Node.js 24.19.0, npm 11.17.0, Git 2.55.0.windows.5, and Kiro CLI 3.7.1. |
| Frontend | React 19.3.1, TypeScript 7.0.2, Vite 8.4.0, Tailwind CSS 4.3.5. Type checking and the production build passed. The npm install reported zero known vulnerabilities at install time. `plotly.js-dist-min` 4.3.1 resolved from npm for later integration. |
| Backend | FastAPI 0.165.0 and Uvicorn 0.55.0. Pytest 9.2.0, Hypothesis 6.170.24, StatsForecast 2.1.1, LightGBM 4.7.0, and Plotly 7.2.0 imported in the same environment. The health contract test and `pip check` passed. |
| End to end | Uvicorn returned HTTP 200 and `{"status":"ok"}` on port 8000. Vite served the app on port 5173 and proxied the same response. Headless Chrome waited for the React health indicator to show **API connected**. |
| Dataset | 4,033 hourly ISNE observations, July 8 at 00:00 UTC through December 23 at 00:00 UTC in 2024. The unadjusted actual-demand column is in MW. All values are finite and positive, with zero missing observations, gaps, or duplicates. The preparer reproduced the SHA-256 in the [provenance manifest](../data/demo/electricity_isne_hourly_v1.json). |

## Verification commands

The README contains the setup, server, and fixture commands. These were the main checkpoint checks from the repository root.

```powershell
git init -b main
git rev-parse --show-toplevel
git check-ignore -v -- .env frontend/.env.local .venv/pyvenv.cfg frontend/dist/index.html data/raw/EIA930_BALANCE_2024_Jul_Dec.csv data/demo/electricity_isne_hourly_v1.csv
python scripts/prepare_electricity.py
python scripts/prepare_electricity.py --check
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest backend
python -m compileall -q backend/ghostforecast scripts
npm.cmd ci --prefix frontend --offline --no-audit --no-fund
npm.cmd run build --prefix frontend
git add -- .
git diff --cached --check
git -c user.name=Codex -c user.email=codex@local.invalid commit -m 'Prepare GhostForecast for Kiro implementation'
git log -1 --oneline
git status --short
git remote -v
```

Installation used repo-local `pip install` and `npm install`, with network access for the EIA and public package registries. The smoke test started both dev servers and exercised the direct endpoint, proxy, and browser. Before committing, a credential-pattern scan covered staged text and the ignore check confirmed that the CSVs, environments, and generated outputs stay local while `.kiro/`, the example env file, and manifests remain trackable.

## First implementation tasks

1. Write the genuine Kiro baseline spec using the [PRD](PRD.md#acceptance-criteria), [API contract](ARCHITECTURE.md#first-api-contract), [statistical protocol](STATISTICAL_METHODS.md#data-availability-and-origins), and [UI plan](UI_UX.md). Keep the liveness endpoint independent of data loading.
2. Add fixture validation at the backend boundary, then implement the fixed rolling origins, Seasonal Naive adapter, and pooled MAE. Test a hand-computed example and mutate post-cutoff rows to check forecast invariance. The planned fixture should produce 28 folds and 672 scored points.
3. Serve the baseline result through `/api/v1/demo/baseline` and render it with the fold selector and observed-versus-forecast chart. Begin stress scenarios only after the real baseline flow passes in the browser.

## Open items

- The one-hour publication lag is a retrospective assumption. The snapshot has no per-record release timestamps or as-of vintages.
- Keep the local source bytes for reproducibility. If the public file changes, verify and version the replacement before using it. Judge access, redistribution, and the repository license remain owner decisions.
- The dependency resolution was checked on Windows x64 and Python 3.12. Forecast adapters, the Plotly browser chart, and their runtime have yet to be exercised by the application.
