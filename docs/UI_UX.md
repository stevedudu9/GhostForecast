# GhostForecast UI and UX plan

GhostForecast is a forecast intelligence terminal. The launch screen puts the value proposition and the strongest measured contrast in view. In the workspace, the active chart, experiment, or evidence receives the most space. Graphite panels, restrained amber, and the shaded stress window carry the lab identity.

This plan follows the [PRD](PRD.md), [architecture](ARCHITECTURE.md), [statistical methods](STATISTICAL_METHODS.md), and [roadmap](ROADMAP.md). The [design system](DESIGN_SYSTEM.md) specifies the shared tokens, components, and accessibility requirements. Kiro is the primary implementation agent. The [statistical review](#statistical-specification-review) identifies decisions to resolve before implementing the relevant milestone.

The [Scenario explorer](SCENARIO_EXPLORER.md) pairs an editable instruction with a structured confirmation panel before showing separate matrix and audit evidence.

Dataset opens with **Launch Forecast Lab** and a direct link to Vulnerability Search. The guide gives one instruction per screen from Dataset through Scenario Explorer. The strongest benchmark finding puts clean and six-hour-outage MAE on the same scale. These bars and all benchmark findings come from the verified matrix response and link to evidence. The methodology page explains MAE, degradation, coverage, Winkler score, and evaluation limitations. [Submission walk-through](SUBMISSION.md#recording-outline)

## Visual references

| Reference | Visual direction to carry forward |
| --- | --- |
| [Desktop Backtest](design/desktop-backtest.png) | Graphite sidebar, compact run summary, full-width chart, and an exact-values panel below it. |
| [Mobile Stress test](design/mobile-stress-test.png) | Amber selection cues, a compact scenario form, one result comparison, an inline evidence panel, and bottom navigation. |

The source PNGs are visual references. Their numbers, dates, scenario settings, and status badges are illustrative. Populate runtime results from computed data and runtime settings from the resolved configuration. Use the corrected layouts below for production labels, timing, and scope.

### Mockup corrections

| Reference detail | Corrected behavior |
| --- | --- |
| Desktop metrics and controls | The first slice shows **Pooled MAE (MW)**, **Scored forecasts**, and **Evaluation period**, with the fold count as context. Omit RMSE, MAPE, and per-row percentage error from this slice. Show the fixed **24-hour horizon** as metadata. Offer a model selector once there is more than one implemented result. |
| Desktop fold 14 and two-day window | The 17 November issue is in calibration. For the pinned final schedule, fold 14 issues **8 Dec 2024, 00:00 UTC**. Its last available observation ends **7 Dec, 23:00 UTC** and its 24 target hours end from **8 Dec, 01:00 UTC** through **9 Dec, 00:00 UTC**, inclusive. Generate these labels from `issue_at`, `train_end_at`, and returned target points. The issue marker is a boundary. |
| Desktop **Observed vs. Simulated** and exact-values table | In a clean backtest, label the series **Observed demand** and **Forecast**. The corresponding table shows hour ending UTC, observed demand, forecast, and optional absolute error in MW. Reserve **Simulated scoring target** for outcome shocks. |
| Mobile +10%, +20%, +30% and 24-hour shock | Use **0%, +10%, +25%** for outcome shocks. A nonzero shock affects leads **7–12** at each issue. Show the selected fold's affected hour endings. For an issue on 10 Dec at 00:00 UTC, those ends are **07:00–12:00 UTC**. Historical outage instead masks **0, 6, or 24 available pre-issue hours**. At zero severity, show **No hours changed**. |
| Mobile **Observed (shocked)** and comparison scope | Keep **Observed demand**, **Forecast**, and **Simulated scoring target** distinct. Outcome shocks hold the forecast and any interval fixed. Historical outages may change the forecast and use observed targets. Label the clean and stressed MAE summary **Full-run comparison** and label the chart with its selected fold and scope. An affected-lead MAE uses the identical lead subset in the clean reference. |
| Mobile **Baseline**, **Survive**, and **Fail** | Label the same model's reference **Clean MAE**. Keep Seasonal Naive first as the benchmark model. For complete, matched results, **Within tolerance** means `stress MAE ≤ 1.25 × clean MAE` using unrounded scores. A genuine **+25.9%** increase would exceed that tolerance. Missing or incomplete results are **Unavailable**. Show the denominator and keep status tied to the full-run comparison. |
| Mobile model list and navigation | Show available models and shipped destinations. The mockup's full model list is a later view. Use a single bottom navigation below the desktop breakpoint with a compact brand header. |

## Sitemap and navigation

Use one React workspace. At 1024 CSS px and wider, put the wordmark and grouped workspace links in a left rail. Below 1024 px, use a compact brand header and bottom navigation with the same seven main destinations. Use URL fragments and browser Back and Forward. A bookmarked view with no loaded run displays its prerequisite and recovery action.

| View | Entry and purpose | Delivery |
| --- | --- | --- |
| **Dataset** `#dataset` | Default entry. Choose the one supported electricity fixture, review provenance and settings, and run the baseline. | Vertical slice |
| **Backtest** `#backtest` | Read the aggregate error and inspect a daily forecast. Add model and interval controls when their data are available. | Vertical slice |
| **Stress test** `#stress` | Run a fixed preset and compare the clean and stressed forecasts or scoring targets. | Minimum demo |
| **Survival matrix** `#survival` | Compare model results across the clean control and preset scenarios, then inspect a cell. | Minimum demo |
| **Investigator** `#investigator` | Choose a benchmark question and recommendation priority. Inspect automated findings and open their matrix cells or UTC folds. | Implemented with a deterministic summary. An optional provider can prioritize verified findings. |
| **Vulnerability search** `#vulnerability` | Scan severities and lead windows together. Inspect tested breach thresholds and select heatmap cells for the exact evidence. | Implemented with Kiro search and Codex release integration and presentation. |
| **Scenario explorer** `#explore` | Compile an instruction, confirm its structured preview, and view exploratory evidence. | Implemented with an offline parser and saved demo forecast scoring. |
| **Methodology** `#methodology` | Look up metric definitions, source timing, and evaluation limits. | Implemented. |
| **Custom analysis** `#custom` | From Dataset in the opt-in local workspace, choose a CSV, columns and settings. Follow worker progress and inspect the custom matrix and audit. | Implemented locally behind a separate constrained API. |

Expose navigation for implemented views. Within those views, show what action unlocks missing results. Keep the active dataset, run identity, and UTC context near the page heading once a result is loaded. Preserve the selected model, scenario, and fold when the user follows an evidence link or returns to the matrix. View changes put keyboard focus on the new heading. Hold one run context at a time and bind every result to its run and configuration identity.

## User journey

1. **Select the data.** Open Dataset with **New England hourly electricity demand** preselected. Read the source, units, fixture date range, and evaluation setup. With one supported dataset, use a selected radio or a clearly labeled single option. Reveal the verified digest and retrieval date only when the backend supplies them.
2. **Establish the control.** Choose **Run baseline**. Show progress while FastAPI validates the fixture and computes the evaluation. On success, open Backtest with pooled MAE, the scored-row count, and the latest complete daily fold by date. The user can pick any origin and see its forecast, observations, issue time, and last available observation.
3. **Run a controlled stress test.** Open Stress test, choose a mode and severity, and read the affected window and what will be scored. **Run stress test** applies the chosen preset to the frozen evaluation. Inspect the selected fold with the same MW scale across the clean and stressed traces. Select **View survival matrix** to inspect aggregate results.
4. **Compare and drill down.** Find Seasonal Naive and any completed challengers in the matrix. Select a model × preset cell to see the paired comparison, score counts, threshold outcome, and optional coverage. **Inspect fold** opens the matching Stress test or Backtest with that context. **Audit this result** opens the matching Investigator view when available.
5. **Audit the finding.** Read a short finding and expand its evidence record. Check the referenced model, preset, run, sample, metric, and limitations. Follow **Inspect evidence** back to the exact matrix cell, or to the matching fold when the evidence is fold-specific. A computed summary remains available when AI is disabled or fails validation.

## Layouts and screen acceptance

```text
Desktop Backtest
GhostForecast   │ Backtest                        Fixed 24-hour horizon
Dataset         │ Pooled MAE (MW) | Scored forecasts | Evaluation period
Backtest        │ [Previous] [Fold by issue time (UTC)] [Next]
Stress test     │ Issue time | Last available hour | Scored hour endings
Survival matrix │ Observed demand and Forecast (MW)           [Reset view]
Investigator    │ [Chart with issue boundary and 24 scored hour endings]
                │ [Show exact values]

Mobile Stress test
GhostForecast
Stress test / New England hourly demand
[Outcome shock] [Historical outage]
Demand increase [0%] [+10%] [+25%]
Affected window / Leads 7–12 for this nonzero preset
Scoring target / Simulated scoring target
[Run stress test]
Full-run comparison / Clean MAE | Stressed MAE | Tolerance result
Selected fold / Observed demand | Forecast | Simulated scoring target
[Show exact values]
Dataset | Backtest | Stress test | Matrix | Audit
```

| Screen | Layout and components | Acceptance criteria |
| --- | --- | --- |
| **Dataset** | Left-aligned heading, dataset choice and primary action. Use a definition list for source, series, unit, frequency, fixture bounds, and vintage. Place a compact evaluation summary below it on mobile and beside it on desktop. | One demo choice is preselected and keyboard-operable. Proposed metadata is distinguishable from verified data. **Run baseline** calls the planned baseline API once per activation. Missing or invalid data gives an actionable retry state. Verified source, unit, and vintage are visible after success. |
| **Backtest** | Compact metric strip, one plot, fold selector, and fold facts panel. Make **Show data table** available alongside the plot, with a methods disclosure for timing and provenance. | A validated run shows API-derived MAE, fold count, score count, and final dates. The planned fixture yields 28 origins and 672 scored forecasts. The selector switches to that day's 24 aligned points and updates facts and the data table. Issue time, last input, MW, and UTC are visible. If a later model is unavailable, its state and reason are explicit. |
| **Stress test** | A narrow control form beside the shared plot and summary. Below it show the scenario window, comparison scope, and interpretation. On mobile, stack the form above the result. | Each preset displays units, affected window, and the scoring target before execution. A submission locks the configuration for that request. Unsaved edits cannot relabel the visible result. Outcome mode keeps prediction values fixed and labels simulated targets. Input mode shows the untouched observed targets, clean and corrupted-input forecasts, and the pre-issue window. Zero severity matches the control. |
| **Survival matrix** | Full-width semantic table with an inline details section below it. Use a scenario-first view on mobile. | Seasonal Naive remains visible. Each cell shows MAE, count, delta, and explicit status as applicable. A keyboard or touch action opens its details with the correct clean and peer references. Missing or failed comparisons are unavailable, zero clean MAE handles percentage safely, and close resolves focus back to the cell. |
| **Investigator** | Result identity, one short finding, an expandable evidence list, scenario limitations, and links back to the source views. | Every claim references a matching computed result and score count. Links restore the exact comparison or fold. Invalid, missing, or mismatched evidence produces a clear state. No provider or provider failure yields a labeled **Computed summary**. Only a validated provider-assisted result carries an **AI-assisted summary** label. |
| **Vulnerability search** | Parameter form, threshold findings, accessible model grids, and selected-cell evidence. | Grid size reflects the entered severities, windows, and models. A cell opens by mouse, touch, or keyboard. Links restore model, severity, and window even when only the fragment query changes. On mobile, grids scroll within the panel. |
| **Scenario explorer** | Instruction and examples, then structured preview, confirmation, and exploratory results. | Invalid or ambiguous instructions show an actionable message. Only confirmation runs the scenario. Results carry their exploratory scope. |

## Forecast chart and inspection

- Use one responsive Plotly line-chart component. For scored views, label the x-axis **Hour ending (UTC)** and the y-axis **Demand (MW)**. Include the issue marker and visually distinguish it from the last available observation. The initial chart begins at the issue boundary and plots the 24 scored target times. Leave unavailable timestamps and missing values unconnected. Keep the MW range shared across the traces being compared in a fold and identify the comparison context when it changes.
- Plot **Observed demand** as a solid pale line and **Forecast** as a dashed teal line. In outcome mode, show the unchanged forecast, observed demand for reference, and **Simulated scoring target** as a dotted amber line with markers. Shade and label the scored leads affected by the preset. In input mode, compare **Clean forecast** with **Forecast from corrupted inputs** using distinct line styles and the same observed target trace. Mark the pre-issue outage in a separate **Available history** view using the same plot component. Request the affected samples and at least one preceding observed hour for that view. Keep the default scored chart uncluttered.
- Use one tooltip per time with the full UTC date and hour, lead, displayed series values, and MW. Provide a native fold selector and previous/next controls. Enable drag zoom where useful and give users a visible **Reset view** button. Keep page scrolling available on touch, and make legend controls and exact values usable without hover. The expandable HTML table uses the same trace names, values, displayed fold, and optional bounds as the chart. [Plotly hover and formatting](https://plotly.com/javascript/hover-text-and-formatting/)
- When calibration is available, offer a separate **Show nominal 90% interval** control for the selected model. Use a light fill with a boundary in the color of the forecast whose bounds are shown. Show coverage as hits over scored points, the shortfall in percentage points, mean width and mean Winkler score. Label full-run metrics and fold evidence separately, and offer exact bound values in a keyboard-accessible table. Explain that the nominal level applies to each lead's interval and that coverage is empirical. If required calibration or scoring rows are missing, indicate why and keep point results usable.

## Stress scenario controls

Use a native fieldset for **What changes?** and discrete severity choices. Show the resolved window and scoring target as text directly above the run button. One selection runs or retrieves a single scenario across all eligible origins and the baseline plus available challengers. Keep draft settings distinct from the last completed configuration. Preserve the draft if a request fails. Disable duplicate submission during a request and ignore an out-of-date response.

| Preset | Input control and resolved window | Explanation before running |
| --- | --- | --- |
| **Outcome shock** | Increase simulated demand by **0%, 10%, or 25%**. The first preset fixes forecast leads **7–12 hours** at each issue. | The forecast stays fixed. Scoring uses the simulated demand in those six hours. Original observations remain available for context. |
| **Historical outage** | Mask the most recent **0, 6, or 24 available hours** at each issue. The separate **Weekly reference (24 h)** option masks Seasonal Naive's weekly reference window. Show the selected fold's UTC bounds and the donor in **Available history**. | The forecast is rebuilt with those inputs filled from the last observed value before the outage. Chart the resulting forecast separately from the clean forecast. Scoring uses the original observed outcomes. |

Keep presets fixed for the benchmark. The extra weekly-reference outage is documented in the [frozen design](../.kiro/specs/historical-outage/design.md). Use zero severity as a regression check and expose it as a control option. Only add editable windows if a later scoped experiment can bind valid pre-issue inputs or leads 1–24 to a new configuration. Always label outputs as simulations and use language such as “MAE increased under this preset.”

## Forecast Survival Matrix

- Put **Seasonal Naive** first, followed by the challengers. Keep **Clean** as the first column. Group three presets under **Outcome shocks** and four under **Historical input outages**, including the two controls and the separate weekly-reference outage. An unrun result reads **Not run** with an action to prepare the result. A failed or invalid comparison reads **Unavailable** with its reason and available/expected score counts.
- Place **MAE (MW)** first in each completed cell. Add signed change from that model's clean result in MW and, when defined, as a percentage. Show the score count and **Within tolerance** or **Exceeds tolerance** in text. Clean cells show MAE and count without a tolerance badge. Label the provisional rule above the table as **Stressed MAE ≤ 1.25 × clean MAE**. Use the unrounded values for classification and preserve enough precision in details to explain borderline results.
- The default cell covers all 24 scored leads over all 28 origins. A details section shows both MAEs, deltas, sample counts, scenario settings, and the stressed Seasonal Naive peer reference on identical rows when available. For an outcome shock, show affected-lead results only in details and compare them using the identical lead subset in the clean control. Label that scope and keep the tolerance status tied to the full run. If clean MAE is zero, suppress the relative percentage and retain the absolute change and rule. Optional measured coverage and width are supplemental fields, outside the initial tolerance rule.
- Use an HTML table with row and column headers and named cell buttons. Switch between absolute MAE, relative degradation and signed mean forecast error. Shade cells by the active metric, taking the magnitude for signed error. Keep the 25% tolerance decision independent of the shading and label it in text. On narrow screens use a scenario selector and retain all four model rows. Highlight column leaders using unrounded values and show the separate accuracy, robustness and recorded evaluation times below the evidence.
- The interval comparison views show **Empirical coverage** and **Mean Winkler score**. Highlight the available coverage closest to nominal and the lowest mean Winkler score separately. The interval cells show hits and denominators, plus coverage shortfall or mean width for the active view. The point MAE tolerance remains a separate rule.

## System states

| State | Visible behavior and recovery |
| --- | --- |
| No run yet | Backtest offers **Run baseline**. Stress test sends the user to the baseline. Survival matrix opens saved results directly and links to the relevant preparation step when a cell has no result. Investigator prompts for a completed result. Use one primary recovery action. |
| Computing | Keep headings, controls, and plot area stable. Say **Running baseline…** or **Running stress test…** with a polite live status and an indeterminate indicator. Show verified progress only if the backend provides it. A previous successful result may remain with its original labels and a **Showing previous result** notice. |
| Missing or invalid dataset | Map `DEMO_DATA_MISSING` and `DEMO_DATA_INVALID` to distinct plain-language messages. Provide the preparation or verification instructions, then **Retry**. Display the result area only when data validate. |
| API unavailable or request timed out | Keep draft settings and any completed result under its original context. Offer **Retry** for the submitted configuration once the request has ended. Show one contextual error message and prevent duplicate runs. |
| Model failure or incomplete alignments | Show the failing model, score count, and available recovery. Keep the valid controls and results. Mark the paired comparison unavailable and leave its MAE blank. |
| Interval or evidence missing | Keep the valid point result. Explain why the selected interval or audit is unavailable. If complete computed evidence exists, show the computed summary even when an AI provider fails. |
| Chart load failure | Keep metrics and make the exact-value table immediately available. Offer a chart retry if the data are still valid. |

Announce loading and selection updates without moving focus. Focus a required decision only when the next action depends on it. Avoid flashing, animated plots, full-screen blocking overlays, and indefinite decorative motion.

## Responsive acceptance

Use the [design system](DESIGN_SYSTEM.md#responsive-behavior) for breakpoint layouts and reusable components. Verify at 320, 390, 768, 1024, and 1280 CSS px. Check that bottom navigation and side panels leave focused elements visible, plot and table values are reachable, and the selected context survives view changes. Test the shipped journey using a keyboard, including error recovery and focus return from evidence details. See the [accessibility requirements](DESIGN_SYSTEM.md#accessibility-requirements).

## Solo implementation sequence

1. **Vertical slice.** Build a shell, dataset choice, metric strip, fold picker, one reusable Plotly chart, and its table against the planned `GET /api/v1/demo/baseline` contract. The screen can show planned fixture details before the request and verified metadata after it. A dataset catalog, upload flow, and separate readiness API can wait.
2. **Minimum demo.** Reuse the chart for the two presets. Add the matrix and inline details with Seasonal Naive and the first working challenger. Run scenarios on demand or serve computed, versioned preset runs if live runtime is too slow. Use an HTML table, simple controls, and one plot on screen at a time.
3. **Later evidence.** Add interval controls when calibration exists, and additional models as they are validated. Add computed investigator summaries before any provider. For these later views, agree backend fields for explicit observed and scored outcomes, affected lead and history bounds, clean-run identity, expected/valid counts, coverage, and evidence IDs. Keep scores and threshold decisions server-side.

## Statistical specification review

The described development, calibration, and final periods are chronologically consistent under the assumed lag. At issue time `c`, training ends at `c − 1h` and leads 1–24 score `c + 1h` through `c + 24h`. These are adapter steps 2–25. The separate periods leave a one-day gap for labels to mature. There are 28 final origins and 672 planned scored rows, and `n = 30` gives the 28th ordered residual at nominal 90%. These are protocol checks. The [pinned EIA fixture](../data/demo/electricity_isne_hourly_v1.json) has been checked for hourly completeness, and its point-in-time vintages remain unverified.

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
| **Delivery decisions remain open.** The fixture is pinned with ISO New England actual demand in MW and continuous UTC timestamps. Redistribution, cold run time, and the optional AI provider remain open. | Use the pinned fixture for scoring. If a replacement period is needed, apply a documented coverage rule before looking at accuracy. Measure the first challenger and choose live or generated results. Keep provider approval independent of the computed audit path. |
