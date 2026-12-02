# Forecast Lab redesign

## Scope and attribution

This branch starts at the verified public checkpoint `13b31b42aa93981c5e859ff7b7b4341d17ecc087`. The changes cover presentation, frontend navigation, and evidence inspection. The forecast algorithms, fixture, release archive, evaluation targets, calibration, scenarios, API contracts, and deployment settings are shared with that checkpoint.

Codex designed and implemented this redesign. Kiro designed and implemented automated vulnerability search, its tests, the original search interface, and associated integrations. Codex's changes to that feature cover presentation, cell selection, keyboard focus, and same-page link restoration.

## Audit and design decisions

| Observed issue | Redesign |
| --- | --- |
| The launch page deferred proof until below a tall heading and guided-step list. | Put launch and search actions next to the measured AutoARIMA clean and outage errors. The bars share a zero baseline and consume the existing matrix results. |
| The dataset view gave little at-a-glance information about the fixture. | Show its pinned date range, cadence, row count, and validation. Put provenance and lag assumptions in a disclosure. Once loaded, show the latest evaluated fold's observed range separately from fixture metadata. |
| Scenario Explorer was available through contextual links and a footer. | Give all seven demo tools consistent navigation and show the current dataset in the workspace bar. Keep local CSV analysis marked as a separate profile. |
| Backtest details and stress comparison tables competed with the chart. | Put the shared chart next to or immediately after the active controls. Move secondary comparison and exact-value evidence below it. Keep UTC, units, and the model visible. |
| Outcome and outage controls felt similar despite changing different inputs. | Place a concise scoring explanation next to the scenario control. The chart uses amber for simulated targets and indigo for the forecast from corrupted inputs. |
| The Investigator used the same presentation for most results. | Feature the first computed finding, separate interpretations and recommendations by label, and keep supporting results and assumptions in disclosures. The demo summary is deterministic. |
| Search results were difficult to scan and the original mobile grid expanded the page. | Collapse parameters after success, lead with thresholds, and keep each model grid inside a labeled scroll region. Give cells explicit status, arrow-key navigation, and a focused evidence panel. |
| Switching between search links on the same screen could leave a stale cell selected. | Resolve the current fragment on navigation and reuse the loaded search only for the matching search ID. Keep evidence links and return focus connected to the triggering cell. |
| Scenario entry needed clearer examples and confirmation. | Separate instructions, structured preview, and confirmed results. Explain supported lead and severity input at the field. |

The [design system](DESIGN_SYSTEM.md) records the component rules and palette. The [UI and UX plan](UI_UX.md) records routes and evidence behavior.

## Research and skills

- Used the installed **Frontend Design** skill for art direction, typography, and visual critique. Used **ImageGen** in built-in mode to generate a launch and search concept sheet before implementation. The generated sheet is a reference in the review package. It is excluded from the application runtime.
- Read the upstream **OpenAI Frontend App Builder** and **Frontend Testing and Debugging** guidance for concept-first review and browser verification. These were reviewed as source references. No Build Web Apps plugin was installed. [App Builder](https://github.com/openai/plugins/tree/main/plugins/build-web-apps/skills/frontend-app-builder) · [Testing and Debugging](https://github.com/openai/plugins/tree/main/plugins/build-web-apps/skills/frontend-testing-debugging)
- Applied **Vercel Web Interface Guidelines** for visible focus, labeled controls, local table overflow, native elements, color scheme, and URL state. Reviewed the upstream **UI/UX Pro Max** project. Its scripts and packages were not installed or executed. [Vercel guidelines](https://github.com/vercel-labs/web-interface-guidelines) · [UI/UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill)
- Linear informed the quiet navigation and consistent headers. TradingView informed trace labels and shared axes. Grafana informed the heatmap and drill-down. Bloomberg informed dense evidence presentation. Carbon and Geist informed accessibility and visual hierarchy. [Linear](https://linear.app/now/how-we-redesigned-the-linear-ui) · [TradingView](https://www.tradingview.com/support/solutions/43000543053-compare-see-how-symbols-perform-side-by-side/) · [Grafana](https://grafana.com/docs/grafana/latest/panels-visualizations/visualizations/heatmap/) · [Bloomberg](https://www.bloomberg.com/professional/products/bloomberg-terminal/) · [Carbon](https://carbondesignsystem.com/data-visualization/overview/) · [Geist](https://vercel.com/geist/introduction)

## Reproduce the check

Start either local production profile using the [deployment instructions](DEPLOYMENT.md). Run the browser harness with Playwright in a test environment. Provide the local `axe.min.js` from Axe Core 4.10.3 to include WCAG-tagged checks. The runner accepts an existing Chromium executable through `--executable`. It can also use Playwright's managed Chromium.

```powershell
python scripts/verify_ui.py http://127.0.0.1:8080 --stage after --screens ./ui-screens --axe ./axe.min.js
```

Use `--live --widths 390 1440` for the combined image. That mode enters the CSV workspace and verifies results from an in-memory synthetic fixture. Use `--stage before --widths 390 1440` against the frozen checkpoint for comparison captures. Add `--all-evidence` to resolve every unique link shown by the landing and tested Investigator reports. The browser automation reports page errors, console errors, failed requests, overflowing screens, and Axe findings.

On Windows use a short, isolated pytest base directory. Longer temporary paths can prevent extraction of the hashed artifact filenames.

## Verification results

| Check | Result |
| --- | --- |
| Python regression | 210 passed. StatsForecast emitted 20 convergence warnings in the existing model-comparison tests. |
| TypeScript and Vite | Typecheck and both production modes passed. Initial demo JS and CSS went from 103.16 kB to 105.96 kB gzip. The 384.75 kB gzip Plotly chunk loaded only when needed. |
| Responsive Chromium | The final demo exercised 62 viewport and screen states at 320, 390, 768, 1024, 1440, and 1920 px. Chromium reported no page overflow, clipped controls, console errors, or unexpected request failures. An injected baseline 503 recovered through **Retry baseline**. |
| Evidence links | 94 unique benchmark destinations and 21 search-cell destinations resolved to matching evidence. Repeated navigation between search fragments selected the intended cell. |
| Axe Core 4.10.3 | Zero findings in 22 demo scans and 26 combined-profile scans at 390 and 1440 px. The combined profile also completed a synthetic CSV workflow on both widths. |
| Local performance | Seven cold Chromium contexts per build had median first contentful paint of 212 ms before and 248 ms after. The verified landing with fonts took 278 ms before and 351 ms after. This measures local loopback and browser work, without network throttling. |
| Docker | Both profiles built and started with their documented resource limits during verification. The final Docker-only rerun was blocked by the approval service's usage limit. The exact final frontend builds passed the local demo and combined-profile browser checks outside Docker. |

## Limits

The chart code keeps Plotly lazy-loaded. The full chart is also available as an exact-value table. Local browser tests use Chromium, including touch emulation. Screen-reader behavior and other browser engines require manual checks. Search links retain the existing server-side evidence lifetime. The combined profile remains an opt-in local deployment.
