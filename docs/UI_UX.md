# GhostForecast UI and UX plan

GhostForecast should feel like a research lab instrument. The forecast plot and its evidence take up the most space. Dark graphite surfaces, restrained amber, and a shaded stress window carry the Halloween influence. **Break your forecasts before reality does.** can appear once on the dataset screen. The rest of the interface uses plain terms for data, forecasts, and experiments.

This plan follows the [PRD](PRD.md), [architecture](ARCHITECTURE.md), [statistical methods](STATISTICAL_METHODS.md), and [roadmap](ROADMAP.md). Kiro is the primary implementation agent. The [statistical review](#statistical-specification-review) identifies decisions to resolve before implementing the relevant milestone.

## Sitemap and navigation

Use one React workspace with five views. Put the wordmark and view links across the desktop header. On narrow screens use one labeled **View** selector with the same labels and order. Use URL fragments and ordinary browser Back/Forward for view navigation. Keep selection and results in memory for the local demo. A bookmarked view with no loaded run displays its prerequisite and recovery action.

| View | Entry and purpose | Delivery |
| --- | --- | --- |
| **Dataset** `#dataset` | Default entry. Choose the one supported electricity fixture, review provenance and settings, and run the baseline. | Vertical slice |
| **Backtest** `#backtest` | Read the aggregate error and inspect a daily forecast. Add model and interval controls when their data are available. | Vertical slice |
| **Stress test** `#stress` | Run a fixed preset and compare the clean and stressed forecasts or scoring targets. | Minimum demo |
| **Survival matrix** `#survival` | Compare model results across the clean control and preset scenarios, then inspect a cell. | Minimum demo |
| **Investigator** `#investigator` | Audit an evidence-linked finding. Start with a computed summary and optionally enable an approved AI provider. | Later milestone |

Expose navigation for implemented views. Within those views, show what action unlocks missing results. Keep the active dataset, run identity, and UTC context near the page heading once a result is loaded. Preserve the selected model, scenario, and fold when the user follows an evidence link or returns to the matrix. View changes put keyboard focus on the new heading. Hold one run context at a time and bind every result to its run and configuration identity.

## User journey

1. **Select the data.** Open Dataset with **New England hourly electricity demand** preselected. Read the source, units, fixture date range, and evaluation setup. With one supported dataset, use a selected radio or a clearly labeled single option. Reveal the verified digest and retrieval date only when the backend supplies them.
2. **Establish the control.** Choose **Run baseline**. Show progress while FastAPI validates the fixture and computes the evaluation. On success, open Backtest with pooled MAE, the scored-row count, and the latest complete daily fold by date. The user can pick any origin and see its forecast, observations, issue time, and last available observation.
3. **Run a controlled stress test.** Open Stress test, choose a mode and severity, and read the affected window and what will be scored. **Run stress test** applies the chosen preset to the frozen evaluation. Inspect the selected fold with the same MW scale across the clean and stressed traces. Select **View survival matrix** to inspect aggregate results.
4. **Compare and drill down.** Find Seasonal Naive and any completed challengers in the matrix. Select a model × preset cell to see the paired comparison, score counts, threshold outcome, and optional coverage. **Inspect fold** opens the matching Stress test or Backtest with that context. **Audit this result** opens the matching Investigator view when available.
5. **Audit the finding.** Read a short finding and expand its evidence record. Check the referenced model, preset, run, sample, metric, and limitations. Follow **Inspect evidence** back to the exact matrix cell, or to the matching fold when the evidence is fold-specific. A computed summary remains available when AI is disabled or fails validation.

## Layouts and screen acceptance

```text
Desktop forecasting view
┌ GhostForecast    Dataset   Backtest   Stress test   Survival matrix ┐
│ Backtest          New England demand     Snapshot backtest · UTC   │
│ Pooled MAE (MW)     Scored forecasts     Evaluation period         │
├──────────────── Chart and exact values ───────────────┬───────────┤
│ [Origin selector]  [Model when available]  [Reset]      │ Fold facts│
│ Observed / Forecast                                    │ Issue UTC │
│       Plotly time series and labeled issue marker      │ Last input│
│ [Show data table]                                      │ Fold MAE  │
└────────────────────────────────────────────────────────┴───────────┘

Mobile reading order
Heading → View selector → Run context → Metric strip → Fold controls
→ Chart and legend → Fold facts → Show data table → Next action
```

| Screen | Layout and components | Acceptance criteria |
| --- | --- | --- |
| **Dataset** | Left-aligned heading, dataset choice and primary action. Use a definition list for source, series, unit, frequency, fixture bounds, and vintage. Place a compact evaluation summary below it on mobile and beside it on desktop. | One demo choice is preselected and keyboard-operable. Proposed metadata is distinguishable from verified data. **Run baseline** calls the existing baseline API once per activation. Missing or invalid data gives an actionable retry state. Verified source, unit, and vintage are visible after success. |
| **Backtest** | Compact metric strip, one plot, fold selector, and fold facts panel. Make **Show data table** available alongside the plot, with a methods disclosure for timing and provenance. | A validated run shows API-derived MAE, fold count, score count, and final dates. The planned fixture yields 28 origins and 672 scored forecasts. The selector switches to that day's 24 aligned points and updates facts and the data table. Issue time, last input, MW, and UTC are visible. If a later model is unavailable, its state and reason are explicit. |
| **Stress test** | A narrow control form beside the shared plot and summary. Below it show the scenario window, comparison scope, and interpretation. On mobile, stack the form above the result. | Each preset displays units, affected window, and the scoring target before execution. A submission locks the configuration for that request. Unsaved edits cannot relabel the visible result. Outcome mode keeps prediction values fixed and labels simulated targets. Input mode shows the untouched observed targets, clean and corrupted-input forecasts, and the pre-issue window. Zero severity matches the control. |
| **Survival matrix** | Full-width semantic table with an inline details section below it. Use a scenario-first view on mobile. | Seasonal Naive remains visible. Each cell shows MAE, count, delta, and explicit status as applicable. A keyboard or touch action opens its details with the correct clean and peer references. Missing or failed comparisons are unavailable, zero clean MAE handles percentage safely, and close resolves focus back to the cell. |
| **Investigator** | Result identity, one short finding, an expandable evidence list, scenario limitations, and links back to the source views. | Every claim references a matching computed result and score count. Links restore the exact comparison or fold. Invalid, missing, or mismatched evidence produces a clear state. No provider or provider failure yields a labeled **Computed summary**. Only a validated provider-assisted result carries an **AI-assisted summary** label. |

## Forecast chart and inspection

- Use one responsive Plotly line-chart component. For scored views, label the x-axis **Hour ending (UTC)** and the y-axis **Demand (MW)**. Include the issue marker and visually distinguish it from the last available observation. The initial chart begins at the issue boundary and plots the 24 scored target times. Leave unavailable timestamps and missing values unconnected. Keep the MW range shared across the traces being compared in a fold and identify the comparison context when it changes.
- Plot **Observed demand** as a solid pale line and **Forecast** as a dashed teal line. In outcome mode, show the unchanged forecast, observed demand for reference, and **Simulated scoring target** as a dotted amber line with markers. Shade and label the scored leads affected by the preset. In input mode, compare **Clean forecast** with **Forecast from corrupted inputs** using distinct line styles and the same observed target trace. Mark the pre-issue outage in a separate **Available history** view using the same plot component. Request the affected samples and at least one preceding observed hour for that view. Keep the default scored chart uncluttered.
- Use one tooltip per time with the full UTC date and hour, lead, displayed series values, and MW. Provide a native fold selector and previous/next controls. Enable drag zoom where useful and give users a visible **Reset view** button. Keep page scrolling available on touch, and make legend controls and exact values usable without hover. The expandable HTML table uses the same trace names, values, displayed fold, and optional bounds as the chart. [Plotly hover and formatting](https://plotly.com/javascript/hover-text-and-formatting/)
- When calibration is available, offer a separate **Show nominal 90% interval** control for the selected model. Use a light fill with a boundary and a named legend entry. Report measured coverage as hits over scored points, percentage, and mean width in MW. Explain that the nominal level applies to each lead's interval and that coverage is measured over the displayed scope. If required calibration or scoring rows are missing, indicate why that interval or aggregate is unavailable. Keep point results usable.

## Stress scenario controls

Use a native fieldset for **What changes?** and discrete severity choices. Show the resolved window and scoring target as text directly above the run button. One selection runs or retrieves a single scenario across all eligible origins and the baseline plus available challengers. Keep draft settings distinct from the last completed configuration. Preserve the draft if a request fails. Disable duplicate submission during a request and ignore an out-of-date response.

| Preset | Input control and resolved window | Explanation before running |
| --- | --- | --- |
| **Outcome shock** | Increase simulated demand by **0%, 10%, or 25%**. The first preset fixes forecast leads **7–12 hours** at each issue. | The forecast stays fixed. Scoring uses the simulated demand in those six hours. Original observations remain available for context. |
| **Historical outage** | Mask the most recent **0, 6, or 24 available hours** at each issue. Show the selected fold's affected UTC bounds and last known value before the masked window where available. | The forecast is rebuilt with those inputs filled from the last available value before the outage. Scoring uses the original observed outcomes. |

Keep presets fixed for the benchmark. Start with the two nonzero severities per mode. Use zero severity as a regression check and expose it as a control option. Only add editable windows if a later scoped experiment can bind valid pre-issue inputs or leads 1–24 to a new configuration. Always label outputs as simulations and use language such as “MAE increased under this preset.”

## Forecast Survival Matrix

- Put **Seasonal Naive** first, followed by implemented challengers. Keep **Clean** as the first column and group the two severities under **Outcome shock** and **Historical outage**. Show at most these five columns for the minimum demo. An uncleared or unrun result reads **Not run** with an action to run the preset. A failed or incomplete comparison reads **Unavailable** with its reason and available/expected score counts.
- Place **MAE (MW)** first in each completed cell. Add signed change from that model's clean result in MW and, when defined, as a percentage. Show the score count and **Within tolerance** or **Exceeds tolerance** in text. Clean cells show MAE and count without a tolerance badge. Label the provisional rule above the table as **Stressed MAE ≤ 1.25 × clean MAE**. Use the unrounded values for classification and preserve enough precision in details to explain borderline results.
- The default cell covers all 24 scored leads over all 28 origins. A details section shows both MAEs, deltas, sample counts, scenario settings, and the stressed Seasonal Naive peer reference on identical rows when available. For an outcome shock, show affected-lead results only in details and compare them using the identical lead subset in the clean control. Label that scope and keep the tolerance status tied to the full run. If clean MAE is zero, suppress the relative percentage and retain the absolute change and rule. Optional measured coverage and width are supplemental fields, outside the initial tolerance rule.
- Use an HTML table with row and column headers and named cell buttons. Use muted green and amber-red fills as secondary status cues. On mobile use a scenario selector and a narrow table listing every model with **Clean MAE**, **Scenario MAE**, and a tappable status/detail row. Keep the baseline and selected scenario header visible in the view. This preserves model comparison without requiring page-level horizontal scrolling.

## System states

| State | Visible behavior and recovery |
| --- | --- |
| No run yet | Backtest offers **Run baseline**. Stress test sends the user to the baseline. Survival matrix prompts for a stress test. Investigator prompts for a completed result. Use one primary recovery action. |
| Computing | Keep headings, controls, and plot area stable. Say **Running baseline…** or **Running stress test…** with a polite live status and an indeterminate indicator. Show verified progress only if the backend provides it. A previous successful result may remain with its original labels and a **Showing previous result** notice. |
| Missing or invalid dataset | Map `DEMO_DATA_MISSING` and `DEMO_DATA_INVALID` to distinct plain-language messages. Provide the preparation or verification instructions, then **Retry**. Display the result area only when data validate. |
| API unavailable or request timed out | Keep draft settings and any completed result under its original context. Offer **Retry** for the submitted configuration once the request has ended. Show one contextual error message and prevent duplicate runs. |
| Model failure or incomplete alignments | Show the failing model, score count, and available recovery. Keep the valid controls and results. Mark the paired comparison unavailable and leave its MAE blank. |
| Interval or evidence missing | Keep the valid point result. Explain why the selected interval or audit is unavailable. If complete computed evidence exists, show the computed summary even when an AI provider fails. |
| Chart load failure | Keep metrics and make the exact-value table immediately available. Offer a chart retry if the data are still valid. |

Announce loading and selection updates without moving focus. Focus a required decision only when the next action depends on it. Avoid flashing, animated plots, full-screen blocking overlays, and indefinite decorative motion.

## Design system and responsive rules

| Token | Value and use |
| --- | --- |
| Canvas / surface / raised surface | `#11161D` / `#19212B` / `#232D39`. Use thin dividers at information boundaries and one raised surface for an active detail panel. |
| Text / secondary text | `#F0F2F5` / `#AAB6C4`. Use the secondary tone for axes, source dates, and explanatory text that remains necessary to read. |
| Action / focus | `#E8B578` amber with `#11161D` button text. Use a solid visible focus ring with an offset. Use `#718399` for meaningful control outlines. |
| Data marks | `#E5ECF4` observed, `#79D4D1` forecast, `#E8B578` simulated target, `#C5ACF2` corrupted-input forecast. Distinguish series by labels, dashes, or markers as well as hue. |
| States | `#9ED5BC` within tolerance, `#F2AAA3` exceeds tolerance or error with distinct text, `#AAB6C4` unavailable. |
| Typography | Instrument Sans with a system sans-serif fallback. Use one family throughout navigation, labels, and Plotly. Use tabular numerals for metrics and right-align numbers in tables. Page heading 32/40 px desktop, 26/34 px mobile. Section title 20/28 px. Body 16/24 px and supporting text 14/20 px. Keep prose left-aligned and about 72 characters wide. |
| Spacing and shape | 4 px base with 8, 12, 16, 24, 32, and 48 px spacing steps. Use 6 px corners on controls and thin borders. Give interactive elements at least 44 px of height and width when standalone. |

- **Desktop, 1024 px and up.** Use a centered canvas up to 1360 px with 32 px gutters. Give charts roughly three quarters of the Backtest content width. Use a 280–320 px side region for fold facts or the Stress test form and a chart around 400 px tall. Let the matrix use the full content width.
- **Tablet, 768–1023 px.** Reduce gutters to 24 px. Stack fold facts and forms as width requires. Keep the matrix in scenario-first mode until it can display all columns with legible labels.
- **Mobile, 320–767 px.** Use 16 px gutters, single-column reading order, full-width controls, and a chart around 280 px tall with fewer ticks. Wrap labels and keep units visible. Confine unavoidable scroll for exact-value tables to their own labeled region. Ensure browser zoom and font enlargement keep the primary action and evidence links usable.
- **Cross-screen acceptance.** Verify at 320, 390, 768, and 1280 CSS px with no clipped controls or page-level overflow. Verify keyboard-only Dataset → Backtest → Stress test → Matrix → Investigator when those views ship, including focus return from details and actionable errors. Target 4.5:1 contrast for normal text and 3:1 for meaningful control outlines and data marks against their backgrounds. Provide visible labels and a keyboard or touch path to every value. Respect reduced-motion preferences. [WCAG 2.2](https://www.w3.org/TR/WCAG22/)

## Solo implementation sequence

1. **Vertical slice.** Build a shell, dataset choice, metric strip, fold picker, one reusable Plotly chart, and its table. Use the existing `GET /api/v1/demo/baseline`. The screen can show planned fixture details before the request and verified metadata after it. A dataset catalog, upload flow, and separate readiness API can wait.
2. **Minimum demo.** Reuse the chart for the two presets. Add the matrix and inline details with Seasonal Naive and the first working challenger. Run scenarios on demand or serve computed, versioned preset runs if live runtime is too slow. Use an HTML table, simple controls, and one plot on screen at a time.
3. **Later evidence.** Add interval controls when calibration exists, and additional models as they are validated. Add computed investigator summaries before any provider. For these later views, agree backend fields for explicit observed and scored outcomes, affected lead and history bounds, clean-run identity, expected/valid counts, coverage, and evidence IDs. Keep scores and threshold decisions server-side.

## Statistical specification review

The described development, calibration, and final periods are chronologically consistent under the assumed lag. At issue time `c`, training ends at `c − 1h` and leads 1–24 score `c + 1h` through `c + 24h`. These are adapter steps 2–25. The separate periods leave a one-day gap for labels to mature. There are 28 final origins and 672 planned scored rows, and `n = 30` gives the 28th ordered residual at nominal 90%. These are protocol checks. The EIA file's completeness remains unverified.

| Finding | Decision or resolution for Kiro |
| --- | --- |
| **Publication time and vintage leakage.** The one-hour EIA lag is typical, and the retrospective extract may contain later revisions. A cutoff on hour-ending timestamps cannot verify that a particular value was known at its issue time. | Label the EIA run **Retrospective snapshot · assumed 1-hour lag**. Preserve the fixture bytes, digest, and retrieval date. A claim of point-in-time validity requires publication timestamps and archived vintages. If strict as-of certification is required for the demo, use verified vintages or a clearly labeled synthetic fixture with controlled availability. Validate future-mutation invariants on a fixed fold in either case. [EIA publication and revision notes](https://www.eia.gov/electricity/930-content/about.html) |
| **The weekly baseline is insensitive to the current outage presets.** Its forecast reads `c − 167h` through `c − 144h`. Even a 24-hour outage only changes `c − 24h` through `c − 1h`. | Keep the short outages as selected. Test that the weekly baseline stays unchanged and explain its source window in evidence. Add a separate, predeclared scenario that reaches the weekly reference only if demonstrating that failure mode becomes a goal. Treat the first result as specific to these windows. |
| **Fixed benchmark versus interactive choices.** The PRD describes an affected-window choice while the methods define fixed windows. Repeatedly selecting windows, thresholds, or model settings after looking at final results would contaminate the benchmark. | Limit the first controls to approved preset and severity choices, display the resolved window, and freeze the planned grid and tolerance before final scoring. Pin the fixture, settings, splits, and preset definitions. A later custom configuration belongs to a versioned exploratory run with its own identity. |
| **LightGBM features can leak through training-row construction or tuning.** Aligning lags to targets or using random internal validation would see data unavailable at the historical issue. | Build every feature vector as of its own historical issue. Admit a training label to the outer fold only after it matures. Fit preprocessing on eligible rows and use earlier chronological validation for tuning or early stopping. Add boundary, feature-mutation, and step-alignment tests before enabling the model. |
| **Corruption scope needs an explicit interpretation.** The latest available rows are modified for each origin, so refitting may change features and training labels derived from those input observations. The next origin starts from its own observed snapshot. | Declare the preset a per-origin input outage simulation. Supply the corrupted history consistently to fitting and feature creation, preserve the source file and scoring outcomes, and compute the fill from the pre-window value. Reset to an untouched snapshot each origin. A persistent outage or inference-only corruption would be a separate protocol. |
| **Conformal coverage and interval width need careful labels.** Lead-specific residuals are serially dependent and the final sample is small. For a fixed complete set of leads and symmetric frozen radii, mean width is unchanged across these stress modes. | Report coverage as empirical, with numerator, denominator, and scope. Show nominal 90% as a per-lead target and avoid claims of joint day-ahead or under-shift coverage. Label the unchanged width as a consequence of using the clean calibration radii. If required rows are missing, leave the full-run interval comparison unavailable. [Time-series conformal research](https://proceedings.mlr.press/v162/zaffran22a.html) |
| **Averages and threshold labels can hide missingness or mislead across reference models.** Stress can reduce MAE by moving simulated outcomes closer to the forecast. A model can stay within its own tolerance and still be less accurate than Seasonal Naive. | Pair clean and stressed runs on identical origin and lead keys using the targets specified for each mode. Compare challengers and Seasonal Naive on the same scenario and scoring targets. Keep all-lead and affected-lead results labeled, show signed deltas, and describe the tolerance as relative to the model's clean error. Leave paired results unavailable on incomplete rows. |
| **UTC seasonality and local demand rhythms can diverge.** The calibration block spans New England's fall clock change. A 168-hour UTC lag can temporarily pair different local hours around that transition. | Keep the declared UTC benchmark and verify that ingestion preserves continuous hourly UTC timestamps through the transition. Document the fixed UTC season and treat local-calendar features as a development-period decision. |
| **Data and delivery assumptions remain open.** The fixture header, actual demand unit, coverage, redistribution decision, cold run time, and optional AI provider are pending. | Validate the source and pin the fixture before scoring. If a replacement period is needed, apply a documented coverage rule before looking at accuracy. Measure the first challenger and choose live or generated results. Keep provider approval independent of the computed audit path. |
