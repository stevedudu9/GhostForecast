# GhostForecast design system

GhostForecast is a graphite-and-amber forecast intelligence terminal. The launch screen pairs the promise with a measured clean-versus-outage comparison. In the lab, a quiet navigation rail gives most of the viewport to the forecast, heatmap, or evidence under inspection. Use amber for selection, focus, and action. On the chart, amber identifies the simulated scoring target.

Use the [desktop Backtest mockup](design/desktop-backtest.png) and [mobile Stress test mockup](design/mobile-stress-test.png) for layout and tone. The [corrected layouts and mockup notes](UI_UX.md#mockup-corrections) specify labels, data, and behavior. The [statistical methods](STATISTICAL_METHODS.md) define the experiment and its decision rule. All numbers in the screenshots are illustrative. Read metrics, counts, dates, series points, and comparison statuses from computed results. Read the horizon and scenario settings from the resolved run configuration.

## Color palette

| Token | Hex | Use |
| --- | --- | --- |
| Canvas | `#0E131A` | Main background and text on an amber button. |
| Navigation rail | `#101720` | Permanent desktop navigation and the mobile brand header. |
| Surface | `#171F28` | Plot, summary cards, tables, and forms. |
| Raised surface | `#202B37` | Lead audit finding, table header, and secondary controls. |
| Primary text | `#F2F5F8` | Headings, labels, and data values. |
| Secondary text | `#B4C1CD` | Metadata, axis labels, help, and unavailable states. |
| Amber | `#FFC265` | Primary action, active navigation, focus ring, and simulated target. |
| Forecast cyan | `#8AD4EC` | Clean forecast and interval controls. |
| Outage indigo | `#B8B8F7` | Forecast from corrupted inputs and outage context. |

| Supporting token | Hex | Use |
| --- | --- | --- |
| Control outline | `#76899E` | Control and chart axis boundary. |
| Quiet rule | `#34414E` | Surface dividers and chart grid lines. |
| Selection surface | `#332819` | Amber-tinted selection background. |
| Within tolerance | `#A9DDCA` on `#213731` | Search cells that remain within tolerance. |
| Exceeds tolerance | `#FFC1B6` on `#472B2F` | Search cells that breach the configured tolerance. |

Use solid surfaces, restrained tints, and 1 px separators. Keep selection, focus, and outcome distinct. A selected result can have an amber row tint and a red or green status inside it.

## Typography and numbers

Use **Instrument Sans** with a system sans-serif fallback. Use a locally bundled font if available and use the same family in Plotly. Keep labels in sentence case, text left-aligned, and prose at roughly 72 characters per line. Use tabular numerals for all metrics and data cells. Right-align comparable numbers and align their headers.

| Role | Size / line height | Weight |
| --- | --- | --- |
| Launch title | 42–90 px fluid | 700 |
| Page title | 30–42 px fluid | 700 |
| Section heading | 20 / 28 px | 600 |
| Body and control labels | 16 / 24 px | 400–550 |
| Metadata, table labels, and chart axes | 14 / 20 px | 400–600 |
| Metric value | 28 / 34 px desktop, 24 / 30 px mobile | 650 |
| Bottom navigation label | 12 / 16 px | 550–650 |

Use grouped integers for counts, one decimal as a default for MW summaries and percentages, and signed change for deltas. Show more precision in details when rounding hides a decision boundary. Keep units in headings or cells and include **UTC** wherever an hour or date range could be ambiguous. Use **Unavailable** or **Not run** where appropriate. A numeric zero means a computed zero.

## Spacing and surfaces

Use a 4 px base with 8, 12, 16, 24, 32, and 48 px steps. Allow 8–12 px between related controls, 14–24 px inside panels, and 24–32 px between major sections. Controls have 6 px corners and panels have 10 px corners. Use one quiet border where it bounds a form or analytical surface. In the launch findings and audit, use rules to separate adjacent entries.

## Sidebar and mobile navigation

- **Desktop.** Use a 218 px left rail. Group Dataset and Backtest under Forecast Lab, Stress test, Survival matrix and Vulnerability search under Stress analysis, and Investigator and Scenario explorer under Evidence. Mark the active link with `aria-current="page"`. Place the active dataset in the workspace bar, and keep the model selector on the screens that use it.
- **Mobile and tablet.** Keep the wordmark above the content and the seven routes in a single bottom navigation. Short names fit narrow screens. Give each destination a meaningful accessible label, and reserve the bar height and safe area in the layout.
- Use view links with browser Back/Forward. Preserve the inspected result when moving between Stress test, matrix, and audit. On view change, move focus to the destination heading. Include a **Skip to main content** link before navigation.

## Buttons and inputs

| Component | Treatment and behavior |
| --- | --- |
| Primary button | Solid amber with canvas-colored text. Use one primary action per section, such as **Run baseline** or **Run stress test**. During an in-flight action, retain the layout, block duplicate submission, and announce progress with text. |
| Secondary button and link | Use an outlined button for **Reset view**, **Retry**, and adjacent fold controls when relevant. Use visibly distinguished text links for evidence navigation. Give icon-only buttons names such as **Previous fold** and **Next fold**. |
| Selector and read-only value | Use a labeled native select for an actual choice, such as fold or available model. Render the pinned horizon, resolved window, and scoring target as text in the relevant context. Associate help and errors with their inputs. |
| Scenario and severity | Use a fieldset and native radios. Pair the selected amber outline and tint with the radio indicator. Units belong in the group label or option. The first outcome-shock options are **0%, +10%, +25%**. Historical outage options are **0, 6, 24 hours**. Show the resolved window and target before the primary action. |
| Focus, invalid, and disabled | Use a visible 2 px amber ring with an offset on focus. Use an explicit message and invalid state for a field error. Use a disabled state only when the action is unavailable, with a visible reason where it affects progress. |

Give standalone actions and choices a 44 × 44 CSS px minimum hit area. Use native radio and select keyboard behavior. Keep the completed run's settings visible while the form is edited or a new request runs.

## Metric cards

Use one compact strip of cards above the Backtest chart. Lead with **Pooled MAE (MW)**, followed by **Scored forecasts** and **Evaluation period**. Use the fold count as context. A single amber line may identify the primary metric. Keep the date card text aligned with the run's dates and the fold's information in the fold controls. Keep a stable slot for each metric while loading and use a status message for the run. If a value is missing, show its explicit state and keep valid metrics visible.

Stress and evidence summaries show **Clean MAE**, **Stressed MAE**, signed **Δ MAE**, and the scored count with a clear scope. Pooled MAE is computed across aligned rows. Label **Full-run comparison**, **Selected fold**, and **Affected leads** where relevant. Keep the same scope on labels and data. The first release uses MAE for accuracy reporting.

## Chart styling

Use one responsive Plotly component with a flat graphite plot, light labels, and quiet grid lines. Label the axes **Hour ending (UTC)** and **Demand (MW)**. Plot the selected fold's returned points with the issue boundary distinct from its last available input. A clean fold has 24 scored points at leads 1–24. Gaps stay visible. Use the same y-range for traces being compared and state the selected scope.

| Series or annotation | Style and label |
| --- | --- |
| Observed demand | `#E5ECF4`, solid line, **Observed demand**. |
| Clean or unchanged forecast | `#8AD4EC`, dashed line, **Forecast** or **Clean forecast** when a stressed forecast is also shown. |
| Simulated scoring target | `#FFC265`, dotted line with markers, **Simulated scoring target**. Label the six affected hour endings and use a faint band or boundary when severity is positive. |
| Forecast from corrupted inputs | `#B8B8F7`, dash-dot line, **Forecast from corrupted inputs**. The scored view keeps the observed targets. An **Available history** view locates the affected input window. |
| Interval and issue marker | Use a translucent forecast-tinted interval with a visible boundary and label **Nominal 90% interval** when available. Use a separate vertical rule and text for issue time. Report measured coverage and mean width with their scope. |

Use an external legend or simple accessible controls for trace visibility, a visible **Reset view** control, and a unified tooltip with UTC time and units. **Show exact values** makes the same quantities available in a semantic HTML table without relying on hover, drawing a box, or pinch gestures. On phones, simplify tick labels and preserve vertical page scroll. An outcome shock changes the scorer's target and keeps predictions and interval bounds fixed. An input outage changes available input and may move the prediction. Its observed scoring outcomes and the clean calibration radii remain fixed.

## Tables and survival matrix

Use native tables with a caption or visible title, column headings, row headers where applicable, and grouped column headings for scenario families. Use 1 px quiet rules and a restrained zebra tint for dense exact-value rows. Keep units in column headers. In Backtest, use **Hour ending (UTC)**, **Observed demand (MW)**, **Forecast (MW)**, and optional **Absolute error (MW)**. Any scenario-specific fields use the same labels and values as the chart.

On wide screens, put Seasonal Naive first and use columns for Clean and completed or available scenario/severity pairs. A cell carries the MAE, matched score count, and signed absolute and relative change from that model's clean control when defined. Show the provisional rule `stress MAE ≤ 1.25 × clean MAE` near the results. Read the backend decision from unrounded, identically scoped inputs. Zero clean MAE leaves percentage change unavailable. Keep **Within tolerance**, **Exceeds tolerance**, **Not run**, and **Unavailable** distinct with explicit text and, where useful, a supporting icon.

Open a named evidence button or cell button to show an inline detail panel. Preserve context and restore focus to the trigger on close. Details show clean and stressed denominators, the stressed Seasonal Naive peer reference on matching rows, and the relevant fold and affected window. On smaller screens use a scenario selector and one table of models with clean and stressed MAE plus a row-level status and evidence action. Keep Seasonal Naive visible. The Stress test screen can reuse this narrow comparison for a single preset.

## Vulnerability Search

Show the model list, severity grid, lead windows, coverage option, and planned comparison count before running. Collapse parameters after success and keep **Edit parameters** available. Show threshold findings before the full grids. Use separate text for **Within**, **Breach**, and **Preset** so a frozen preset can communicate both its provenance and its tolerance status.

Give each model table one keyboard entry cell. Arrow keys move horizontally or vertically, and Enter or Space opens a cell. Move focus to the evidence title on selection. **Return to grid cell** restores focus to the selected cell. Search links specify the search, model, severity, and lead window. Evidence from a frozen preset can open the corresponding benchmark fold panel. Exploratory cells stay attached to their saved search while the server retains it.

Keep horizontal scrolling within each labeled result table. Give the selected cell, checked controls, and keyboard focus distinct treatments.

## Responsive behavior

| Viewport | Layout |
| --- | --- |
| 320–767 CSS px | Single column, 16 px gutters, bottom navigation, chart around 280 px tall. Stack scenario form, comparison, and evidence. Fit the matrix to the viewport with one scenario and keep status text in the row detail if width is tight. |
| 768–1023 CSS px | 24 px gutters and bottom navigation. Allow metrics and short controls to share rows. Keep the scenario-first matrix and stack chart details as needed. |
| 1024–1279 CSS px | 218 px rail and fluid main gutters. Keep dense chart details inline where legible, with the scenario-first matrix. |
| 1280 CSS px and wider | 218 px rail and fluid gutters. Cap the main column at 1536 px. Use the wide matrix, a 310–470 px plot, and a 265–300 px stress setup column. |

Allow long labels to wrap and avoid page-level horizontal scroll. If an exact-values table requires horizontal scrolling, give it a labeled, keyboard-scrollable region with visible focus. At large text or zoom levels, the available CSS width determines the layout. Keep actions and chart alternatives ahead of decorative elements in the reading order.

## Accessibility requirements

- Target WCAG 2.2 AA. Check 4.5:1 for normal text, 3:1 for large text, and 3:1 for meaningful control outlines, focus, and data marks against their actual backgrounds. The palette is a starting point. Verify composited fills, hover and focus states, and text in the rendered app. Pair chart colors with labels and line patterns. Pair status colors with meaningful text. [WCAG 2.2](https://www.w3.org/TR/WCAG22/)
- Verify a keyboard path through navigation, forms, fold controls, exact values, matrix evidence, and retry actions. Use visible focus, native form groups, semantic tables, and appropriately announced status updates. Keep focused elements visible around sticky navigation and dialogs. Respect reduced-motion preferences.
- Verify 320, 390, 768, 1024, 1440, and 1920 CSS px. Check touch targets, UTC labels, missing and loading states, and evidence focus return. Use semantic tables as the chart alternative. Axe and keyboard checks complement manual screen-reader and zoom checks.
