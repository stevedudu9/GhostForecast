# GhostForecast design system

GhostForecast is a graphite-and-amber research workspace. Use amber for the current location, selected settings, and the primary action. On a chart, amber identifies the simulated scoring target. Quiet panels keep the forecast, comparison, and evidence legible. Attract attention through type size, placement, and contrast. A thin divider, a line pattern, or a raised panel should communicate structure or state.

Use the [desktop Backtest mockup](design/desktop-backtest.png) and [mobile Stress test mockup](design/mobile-stress-test.png) for layout and tone. The [corrected layouts and mockup notes](UI_UX.md#mockup-corrections) specify labels, data, and behavior. The [statistical methods](STATISTICAL_METHODS.md) define the experiment and its decision rule. All numbers in the screenshots are illustrative. Read metrics, counts, dates, series points, and comparison statuses from computed results. Read the horizon and scenario settings from the resolved run configuration.

## Color palette

| Token | Hex | Use |
| --- | --- | --- |
| Canvas | `#11161D` | Page background, sidebar, and text on a solid amber button. |
| Surface | `#19212B` | Chart field, metric cards, tables, and form panels. |
| Raised surface | `#232D39` | Evidence, table headers, and neutral hover surfaces. |
| Primary text | `#F0F2F5` | Headings, labels, and data values. |
| Secondary text | `#AAB6C4` | Metadata, chart axes, instructional copy, and unavailable labels. |
| Amber | `#E8B578` | Primary action, active navigation, selected control, and focus ring. Also the simulated target mark in stress charts. |

| Supporting token | Hex | Use |
| --- | --- | --- |
| Control outline | `#718399` | Borders needed to recognize text inputs, radios, or secondary controls. |
| Quiet rule | `#3B4653` | Decorative panel dividers and chart grid lines. Axis labels and visible controls carry the information. |
| Selection surface | `#3C2D20` | Subtle amber tint behind a selected navigation item, scenario, or result row. |
| Within tolerance | `#9ED5BC` on `#20372E` | Text and a check icon for a complete result within the configured tolerance. |
| Exceeds tolerance | `#F2AAA3` on `#3D2628` | Text and a cross icon for a complete result exceeding the tolerance. Error notices use the same pair and a descriptive error label. |

Use solid surfaces, restrained tints, and 1 px separators. Keep selection, focus, and outcome distinct. A selected result can have an amber row tint and a red or green status inside it.

## Typography and numbers

Use **Instrument Sans** with a system sans-serif fallback. Use a locally bundled font if available and use the same family in Plotly. Keep labels in sentence case, text left-aligned, and prose at roughly 72 characters per line. Use tabular numerals for all metrics and data cells. Right-align comparable numbers and align their headers.

| Role | Size / line height | Weight |
| --- | --- | --- |
| Page title | 32 / 40 px desktop, 26 / 34 px mobile | 650–700 |
| Section heading | 20 / 28 px | 600 |
| Body and control labels | 16 / 24 px | 400–550 |
| Metadata, table labels, and chart axes | 14 / 20 px | 400–600 |
| Metric value | 28 / 34 px desktop, 24 / 30 px mobile | 650 |
| Bottom navigation label | 12 / 16 px | 550–650 |

Use grouped integers for counts, one decimal as a default for MW summaries and percentages, and signed change for deltas. Show more precision in details when rounding hides a decision boundary. Keep units in headings or cells and include **UTC** wherever an hour or date range could be ambiguous. Use **Unavailable** or **Not run** where appropriate. A numeric zero means a computed zero.

## Spacing and surfaces

Use a 4 px base with 8, 12, 16, 24, 32, and 48 px steps. Use 8 px between a label and its control, 12 px between related controls, 16–24 px inside panels, and 24–32 px between major sections. Use 6 px radii for controls and 8 px for panels. Keep cards flat with a border. Use a raised surface for the active evidence panel and clear dividers between sections of a dense comparison.

## Sidebar and mobile navigation

- **Desktop.** Use a 232 px left sidebar with the GhostForecast wordmark above the links. Place Dataset, Backtest, Stress test, Survival matrix, and Investigator in that order, exposing destinations as they ship. Use label and icon, with an amber leading edge and selection tint for the current link. A single navigation landmark contains the links. Mark the active destination with `aria-current="page"`.
- **Mobile and tablet.** Keep the wordmark in the page header and a single bottom navigation. Use Dataset, Backtest, Stress test, Matrix, and Audit as visible labels. The last two accessible names include the visible label followed by the full destination. Distribute the visible links evenly and allow labels to wrap. Reserve space for the bar's actual height and the device safe area so it cannot cover content or focus.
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
| Clean or unchanged forecast | `#79D4D1`, dashed line, **Forecast** or **Clean forecast** when a stressed forecast is also shown. |
| Simulated scoring target | `#E8B578`, dotted line with markers, **Simulated scoring target**. Label the six affected hour endings and use a faint band or boundary when severity is positive. |
| Forecast from corrupted inputs | `#C5ACF2`, dash-dot line, **Forecast from corrupted inputs**. The scored view keeps the observed targets. An **Available history** view locates the affected input window. |
| Interval and issue marker | Use a translucent forecast-tinted interval with a visible boundary and label **Nominal 90% interval** when available. Use a separate vertical rule and text for issue time. Report measured coverage and mean width with their scope. |

Use an external legend or simple accessible controls for trace visibility, a visible **Reset view** control, and a unified tooltip with UTC time and units. **Show exact values** makes the same quantities available in a semantic HTML table without relying on hover, drawing a box, or pinch gestures. On phones, simplify tick labels and preserve vertical page scroll. An outcome shock changes the scorer's target and keeps predictions and interval bounds fixed. An input outage changes available input and may move the prediction. Its observed scoring outcomes and the clean calibration radii remain fixed.

## Tables and survival matrix

Use native tables with a caption or visible title, column headings, row headers where applicable, and grouped column headings for scenario families. Use 1 px quiet rules and a restrained zebra tint for dense exact-value rows. Keep units in column headers. In Backtest, use **Hour ending (UTC)**, **Observed demand (MW)**, **Forecast (MW)**, and optional **Absolute error (MW)**. Any scenario-specific fields use the same labels and values as the chart.

On wide screens, put Seasonal Naive first and use columns for Clean and completed or available scenario/severity pairs. A cell carries the MAE, matched score count, and signed absolute and relative change from that model's clean control when defined. Show the provisional rule `stress MAE ≤ 1.25 × clean MAE` near the results. Read the backend decision from unrounded, identically scoped inputs. Zero clean MAE leaves percentage change unavailable. Keep **Within tolerance**, **Exceeds tolerance**, **Not run**, and **Unavailable** distinct with explicit text and, where useful, a supporting icon.

Open a named evidence button or cell button to show an inline detail panel. Preserve context and restore focus to the trigger on close. Details show clean and stressed denominators, the stressed Seasonal Naive peer reference on matching rows, and the relevant fold and affected window. On smaller screens use a scenario selector and one table of models with clean and stressed MAE plus a row-level status and evidence action. Keep Seasonal Naive visible. The Stress test screen can reuse this narrow comparison for a single preset.

## Responsive behavior

| Viewport | Layout |
| --- | --- |
| 320–767 CSS px | Single column, 16 px gutters, bottom navigation, chart around 280 px tall. Stack scenario form, comparison, and evidence. Fit the matrix to the viewport with one scenario and keep status text in the row detail if width is tight. |
| 768–1023 CSS px | 24 px gutters and bottom navigation. Allow metrics and short controls to share rows. Keep the scenario-first matrix and stack chart details as needed. |
| 1024–1279 CSS px | 232 px sidebar and 32 px main gutters. Keep dense chart details inline where legible, with the scenario-first matrix. |
| 1280 CSS px and wider | 232 px sidebar and 32 px main gutters. Keep the main content up to 1360 px wide. Use the wide matrix and a chart around 400 px tall. A side panel around 280–320 px fits when the remaining chart width is sufficient. |

Allow long labels to wrap and avoid page-level horizontal scroll. If an exact-values table requires horizontal scrolling, give it a labeled, keyboard-scrollable region with visible focus. At large text or zoom levels, the available CSS width determines the layout. Keep actions and chart alternatives ahead of decorative elements in the reading order.

## Accessibility requirements

- Target WCAG 2.2 AA. Check 4.5:1 for normal text, 3:1 for large text, and 3:1 for meaningful control outlines, focus, and data marks against their actual backgrounds. The palette is a starting point. Verify composited fills, hover and focus states, and text in the rendered app. Pair chart colors with labels and line patterns. Pair status colors with meaningful text. [WCAG 2.2](https://www.w3.org/TR/WCAG22/)
- Verify a keyboard path through navigation, forms, fold controls, exact values, matrix evidence, and retry actions. Use visible focus, native form groups, semantic tables, and appropriately announced status updates. Keep focused elements visible around sticky navigation and dialogs. Respect reduced-motion preferences.
- Verify 320, 390, 768, 1024, and 1280 CSS px, plus enlarged text and browser zoom. Check touch targets, UTC labels, missing and loading states, and evidence focus return. Test a screen reader's reading order and access to exact chart values. The design documentation establishes acceptance criteria for the future UI.
