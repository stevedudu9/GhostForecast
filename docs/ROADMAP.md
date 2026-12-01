# Roadmap

## Delivery order

| Priority | Milestone | Exit check |
| --- | --- | --- |
| 1 | **End-to-end baseline.** Use Kiro to spec the EIA fixture, Seasonal Naive, chronological evaluator, MAE, FastAPI response, and React/Plotly view. | A clean local setup computes the run and shows 28 origins and 672 scores in the browser. Timing, forecast alignment, and MAE tests pass. |
| 2 | **Minimum Frankenstein demo.** Implement the two preset stress modes, one StatsForecast challenger, and the survival matrix. Try AutoETS first for the initial challenger. | From the browser, compare the two modes on the same fold, see what changed, and inspect the clean and stressed MAE for both models. Invariant tests cover label separation and zero severity. |
| 3 | **Complete classical comparison.** Add AutoARIMA or the remaining classical model, then improve failure reporting and check cold runtime. | Seasonal Naive, AutoARIMA, and AutoETS share the scoring keys. Failures remain visible and successful comparisons use complete results. |
| 4 | **Uncertainty.** Calibrate lead-specific conformal intervals on the earlier period and surface clean and stressed coverage, width, and sample counts. | Frozen radii are verifiable and the demo labels nominal and observed coverage separately. |
| 5 | **LightGBM challenger.** Build origin-safe lag, rolling, lead, and calendar features and fit with reproducible CPU settings. | The future-mutation test passes, reruns agree on the same setup, and scores align with the baseline and classical models. |
| 6 | **Investigator.** Expose a deterministic summary from validated row and metric evidence. Add an optional provider only if there is time and an approved cost path. | Every rendered claim can be traced to the exact run, scenario, model, metric, and count. Missing or unverified evidence yields an explicit unavailable state or the deterministic summary. |
| 7 | **Vulnerability search (Kiro).** Automated parameter-grid search over saved forecasts. Finds the smallest tested shock that breaches each model's deterioration tolerance; exhaustive non-monotone scan; coverage deficit detection; Investigator integration. | 177 Pytest cases pass (48 new). TypeScript/Vite build passes. Zero diagnostics. API contract, Hypothesis property, and regression tests all pass. |

Aim to finish the baseline by 1 December and the minimum Frankenstein demo by 3 December. Reserve 4 December MYT for a fresh setup, a demo rehearsal, and submission material. Resume optional milestones only once the core flow is reliable. If live challenger fits are slow, rehearse with a locally generated run artifact from the same evaluator. The published window closes **5 December 2026 at 6:00 a.m. MYT**. [Kiroween 2026 official rules](https://kiroween.devpost.com/rules)

## First tasks for Kiro

1. Create a genuine Kiro spec for milestone 1 from the [acceptance criteria](PRD.md#acceptance-criteria), [API contract](ARCHITECTURE.md#first-api-contract), and [timing rules](STATISTICAL_METHODS.md#data-availability-and-origins). Keep reviewable evidence of actual Kiro work in `.kiro/`.
2. Confirm the EIA download header, units, reuse terms, and UTC coverage. Pin the date range and hash with the provenance manifest after checking all 4,033 hours. If the proposed slice fails validation, record the issue and choose a replacement interval before computing performance scores.
3. Create repo-local dependency manifests for Vite/React and Python, resolve the Windows installation, and capture reproducible versions. Verify StatsForecast can import and run a small Seasonal Naive smoke check. Leave LightGBM dependency setup until its milestone.
4. Implement the adapter, fold scheduler, scoring join, and MAE with the hand-calculated and cutoff tests. Then expose the FastAPI contract and connect the browser. Verify success and missing-fixture behavior from the UI.
5. Tag the run protocol and use the functioning baseline to build the two stress presets and first challenger. Freeze demo thresholds and severities before inspecting final-period scenario results.

## Open decisions

| Decision | Default and decision point |
| --- | --- |
| Data quality and reuse | Use the proposed EIA range if it passes validation. Keep the CSV local until redistribution terms and the judge setup are clear. Decide before publishing any data. |
| Judge access and public repository | Develop locally. The owner selects an open-source license and approves the repository and an accessible demo or test build before publication. |
| Fit runtime | Measure the baseline and first challenger on this machine. Decide before the demo whether to compute live or serve a reproducibly generated artifact. |
| Thresholds and severities | Use the documented provisional values for early development. Confirm them before evaluating the final stress block. |
| Investigator provider | Start with the evidence summary. Decide later whether a local or approved hosted provider is needed for the demo. |

Keep the submission write-up tied to the actual implementation history. Reserve time for the public repo, genuine Kiro evidence, judging access, and the short demo recording required by the official rules. [Kiroween 2026 official rules](https://kiroween.devpost.com/rules)
