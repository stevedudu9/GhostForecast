# Statistical methods

The five-model Chronos branch uses the same frozen rolling origins, targets, publication lag, calibration rank and scenarios described below. Chronos-Bolt Small contributes the native median from a fixed checkpoint with up to 2,048 available history hours. All interval comparisons use the same lead-specific conformal method. Pretraining overlap with EIA-930 ISO New England is unknown. [Frozen Chronos protocol and replay results](CHRONOS.md)

This document specifies the frozen electricity benchmark. [Local custom analysis](CUSTOM_ANALYSIS.md#statistical-protocol) defines the separate hourly protocol for uploads.

User-defined experiments keep the clean reference and calibration fixed. Outcome shocks reuse clean forecasts. Live historical outages refit using the same origin cutoffs and score against the original observations. [Scenario explorer protocol](SCENARIO_EXPLORER.md#statistical-rules)

## Data availability and origins

Use one validated hourly electricity series in UTC. Denote the daily issue time by `c` and a forecast lead by `h = 1,…,24`. The backtest models a fixed one-hour publication lag. At `c`, train and construct features from records with `timestamp_utc ≤ c − 1h`. Score against the observed hour endings at `c + h`. An adapter forecasting from the last available observation therefore forecasts steps 1–25 and retains steps 2–25 for the requested leads. The hour ending at `c` is outside both training and scoring for that fold.

The pinned fixture contains the EIA's retrospective `Demand (MW)` series. EIA describes one hour as typical availability for current demand and notes that values can change in later submissions. The download contains hour-ending timestamps, with no per-record initial release time or vintage history. Apply the lag as an explicit protocol convention and label the run **Retrospective snapshot · assumed one-hour publication lag**. To verify what actually appeared by a historical issue time, use data with archived vintages and availability timestamps. [Dataset provenance](../data/demo/electricity_isne_hourly_v1.json) · [EIA publication and revision notes](https://www.eia.gov/electricity/930-content/about.html)

Use expanding history from the fixed fixture start, with at least eight weeks of available observations before the first eligible origin. Advance origins by 24 hours. The initial final block is **25 November through 22 December 2024**, inclusive, at `00:00 UTC`. Its 28 nonoverlapping daily horizons score 672 observations through **23 December 2024, 00:00 UTC**. Earlier final outcomes may join the history of later origins after they mature. Final scores never drive tuning, model selection, threshold selection, or calibration.

Fit transforms within each fold using only its available rows. Construct target-aligned training labels only when their timestamps are available at the fold's cutoff. For any feature, enforce the information boundary of the corresponding historical issue time. Avoid global scaling, two-sided interpolation, same-row target leakage, realized future covariates, and random splits. A UTC calendar feature is known in advance. A revised snapshot is a fixed retrospective dataset, so the assumed lag governs the experiment and does not establish what was available in historical real time. [EIA time reporting and revision notes](https://www.eia.gov/electricity/930-content/about.html)

## Baseline and point accuracy

For Seasonal Naive, set the weekly season to 168 UTC hours. At target `c + h`, predict the observation at `c + h − 168h`, which always precedes the availability cutoff for this horizon. Use the StatsForecast adapter and verify its indexing against this rule on a small known series. Keep Seasonal Naive in every model comparison. [StatsForecast](https://github.com/nixtla/statsforecast)

For `N` aligned scored rows, `MAE = sum(abs(actual − forecast)) / N`, in MW. Pool absolute errors across rows before dividing. Expose fold MAE and the pooled count. Align on issue and lead and verify the target timestamp and unit. Require a complete, matched result set for reported comparisons. On a model failure, show the missing count and mark its comparison unavailable. Avoid silently dropping errors or substituting the baseline for a failed challenger.

## Challenger protocol

- **AutoARIMA and AutoETS.** Fit separately at each origin using the same available history. Select season settings and search limits on earlier development origins and freeze them before calibration or the final block. Try the daily period of 24 first for a bounded fit, and evaluate weekly configurations only if runtime and development evidence justify them. The baseline remains weekly.
- **LightGBM.** Start with one direct model trained on rows that include the forecast lead. Use load lags and trailing aggregates anchored to the historical issue's availability cutoff plus target-time calendar features. Keep labels available by the enclosing fold's cutoff. This permits all 24 leads to be forecast together without reading actuals during the forecast horizon. Tune or stop early using chronological development folds only. Use a pinned CPU build, bounded threads, deterministic settings, and explicit seeds, including any enabled component seeds. Verify repeatability on the selected environment. [LightGBM determinism settings](https://lightgbm.readthedocs.io/en/v4.6.0/Parameters.html)

## Stress scenarios

Fix model settings, final origins, severity, and affected windows in advance. Compute a clean control and then evaluate each mode on a copy. The first presets are deterministic. For later stochastic scenarios, persist base seed `42` and derive stable per-scenario/per-fold streams from a versioned identifier, severity, and issue time, independently of model and execution order. Save resolved parameters and share draws across models.

| Mode | First preset | Forecast input and score target |
| --- | --- | --- |
| Simulated outcome shock | Multiply observed leads 7–12 by `1 + severity` at each origin. Initial preset severities are 0%, 10%, and 25%. | Keep clean forecasts and intervals fixed. Score against the simulated outcomes and display them as simulated. Retain the source observations for comparison and later fold history. |
| Historical-input corruption | Mask the latest `duration_hours` available history rows in each fold and carry the last earlier observed value forward for this preset. Initial durations are 0, 6, and 24 hours. | Rebuild features and refit or rerun from corrupted history. Score against the original held-out observations. Require an earlier observed value for the fill. |

The [frozen historical outage design](../.kiro/specs/historical-outage/design.md) defines those three presets and a separate 24-hour weekly-reference mask covering `c − 167h` through `c − 144h`. The extra window is set by Seasonal Naive's declared forecast inputs. Each fold starts from a fresh observed snapshot and fills only the outage block using its preceding input. The experiment keeps all held-out observations and the clean benchmark unchanged.

Report the affected interval and its units. Compute pooled degradation over all leads with the same weights as the clean control, and allow an affected-lead view for the outcome shock. Later presets can add phase changes, ramps, flatlines, or seeded noise. These simulations measure sensitivity under specified modifications and provide no causal predictions.

## Conformal calibration

Use **9 September through 23 October 2024** for development origins and freeze point-model choices before calibration. Reserve **25 October through 23 November 2024** for 30 clean daily calibration origins using the same rolling-fit protocol. Skip the 24 October and 24 November origins to allow each preceding block's last scored label to mature. The final calibration target ends on 24 November at `00:00 UTC`, so all assumed labels are mature by the first final issue on 25 November. No final fold contributes residuals to calibration.

For each model and horizon, collect the absolute residuals from the clean calibration folds. At nominal 90% (`alpha = 0.10`), choose the `ceil((n + 1) × (1 − alpha))`-th smallest residual using one-based ranks. If the rank exceeds `n`, or if any of the expected 30 residuals is missing, mark the interval unavailable. Use symmetric bounds around each forecast with this radius. Freeze the radius for clean and stressed final runs. Outcome shocks change the scoring outcomes only. Historical corruption can move the center and uses the clean radius to measure degradation without recalibrating on the stress test.

Report empirical coverage with inclusive bounds and the count over all scored rows. Coverage deficit is `max(0, 90 − measured coverage percent)` in percentage points. The mean width is twice the frozen radius averaged over the scored leads. Winkler score in MW adds to each interval width `2/alpha` times the distance of the target outside the interval. Time dependence, refitting, small calibration samples and simulated shifts can weaken classical coverage guarantees based on exchangeability. Label 90% as the marginal target per lead and present final-period coverage as measured. [Calibration protocol](../.kiro/specs/conformal/design.md) · [Time-series conformal research](https://proceedings.mlr.press/v162/zaffran22a.html)

## Survival matrix and evidence

Use models as rows and `clean` plus named scenario/severity pairs as columns. Show each cell's MAE, count, and change in MW from that model's clean control. When clean MAE is positive, report percentage degradation as `100 × (stress MAE / clean MAE − 1)`. When clean MAE is zero, leave that percentage unavailable and retain absolute change. A provisional demo threshold is `stress MAE ≤ 1.25 × clean MAE`, including the zero case. Treat it as an explicit illustrative tolerance. Freeze it before inspecting final stress scores. Display unavailable comparisons separately from pass/fail. Add measured coverage and width when intervals are available. Use the stressed Seasonal Naive score on the same rows as the peer reference.

Each finding should reference its model, scenario, severity, absolute or relative change, denominator, and clean control. The investigator consumes computed evidence and may only render supported claims. Counts and units come from result records. Intentional examples and expected values belong in tests, while the demo and write-up must use computed results.

The robustness summary uses the two nonzero outcome shocks and the three nonzero historical outages. Show the clean reference and both zero-stress controls separately. Calculate the arithmetic mean and maximum of the five pooled, unrounded scenario MAEs and of the five relative changes where defined. An incomplete grid leaves the corresponding full-set aggregate unavailable. Report the number exceeding tolerance alongside the number scored. These are summaries across the declared test set. The experiment supplies no scenario probabilities. Select the smallest MAE or relative degradation per column and the signed error closest to zero, keeping exact ties and excluding undefined values. Mean signed error measures bias and can cancel errors in opposite directions.

## Tests that protect the protocol

| Test | Expected invariant |
| --- | --- |
| Fold boundaries and target alignment | Training ends at `c − 1h` or earlier. The next 24 scored leads begin at `c + 1h`. No scored labels are used for fitting that origin. |
| Future mutation | Changing or appending rows after a fixed origin's cutoff cannot change its forecasts, training data, or derived features. Test the fixed origin rather than a schedule derived from full series length. |
| Baseline arithmetic | A hand-computed fixture catches off-by-one forecast steps and verifies pooled MAE. |
| Stress isolation and seed | Zero severity reproduces clean. Future outcomes can change only in outcome mode. Input corruption cannot mutate original values or touch scoring labels. Repeated seeded runs agree. |
| Calibration boundaries | Calibration scores use previously issued forecasts. Any invalid residual count or rank produces an unavailable interval. Final or stressed labels cannot change frozen radii. |
| Incomplete results | An invalid fixture or model failure produces an explicit unavailable result. Complete comparisons use identical row keys and finite values. |
