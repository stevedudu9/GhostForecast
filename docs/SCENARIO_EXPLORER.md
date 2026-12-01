# Exploratory stress scenarios

Open **Explore a custom scenario** from Stress test, Survival matrix, or Investigator. To work with an uploaded series, start a live CSV analysis and use the explorer below its results. Enter one instruction, review the structured preview, and choose **Confirm and run scenario**. The preview shows the severity, units, window, and whether execution rescales targets or refits forecasts. Editing the instruction invalidates the preview. The resulting Survival Matrix and Statistical Investigator link to the clean and exploratory fold evidence without changing the frozen benchmark or its rankings.

| Offline instruction | Interpretation |
| --- | --- |
| Increase demand by 12.5 percent on leads 3–5 | Multiply each scoring target in the inclusive lead window by 1.125. |
| Multiply targets by 1.15 on leads 7 to 12 | Apply a +15% outcome shock in each fold. |
| Add -2.5 °C starting at lead 4 for 5 hours | Subtract 2.5 °C from each target at leads 4–8. The unit must match the dataset. |
| Mask the last 6 hours of inputs | In the live workspace, mask cutoff ages 0–5. Age 0 is the latest available observation. |
| Remove inputs from 11 to 5 hours before cutoff | In the live workspace, mask cutoff ages 5–11, including both endpoints. |

Instructions are limited to 240 characters. The offline parser asks for clarification when an instruction lacks an explicit window, supplies contradictory directions, or combines scenarios. Lead positions repeat in each fold. Absolute dates, compounds, and changing the forecast horizon from an instruction are unsupported.

## Schema and API

Every scenario is a JSON object with `version: 1` and a supported `kind`. The server rejects extra or duplicate fields and validates the object at both preview and execution.

| Kind | Additional required fields |
| --- | --- |
| `multiplicative` | `severity` from −100 to +100, `unit: "%"`, inclusive integer `first_lead` and `last_lead` within the configured horizon |
| `additive` | Finite `severity` with absolute value up to 10¹², `unit` exactly matching the dataset, inclusive integer `first_lead` and `last_lead` within the configured horizon |
| `historical_outage` | Integer `newest_age_hours` and `duration_hours` from 1–24, with the entire history window within cutoff ages 0–48 |

- `POST /api/v1/demo/exploration/preview` takes `instruction` and `mode`. Its matching `/run` takes the returned `scenario` and `confirmation` and scores saved forecasts in the lightweight process. The same-origin JSON requests are capped at 4 KiB, with one scenario request handled at a time.
- `POST /api/v1/custom/exploration/preview` uses the same preview body and requires the bearer capability of a completed clean job. Its `/run` also takes `csv`. Set it to `null` for outcomes. For outages, send the original CSV so the worker can verify its hash and refit. Poll or cancel via the existing custom job endpoint using the returned job capability.
- Preview confirmations expire after five minutes and bind the normalized scenario to the current reference. A process restart invalidates them. Live clean results may expire sooner if the source job is cleared. Clear the dataset or leave the workspace to discard its retained reference.
- The browser uses `offline` mode. An optional server adapter may implement `ScenarioProvider.compile` and return the same plain JSON schema in `provider` mode. It receives the instruction, unit, horizon, and outage availability, and supplies its own request deadline. It receives no series values, credentials, or executable instructions. Missing providers, invalid outputs, and provider failures produce clarification. No provider is configured by default.

## Statistical rules

Outcome shocks preserve observed values, clean forecasts, and interval bounds. Zero shocks replay the clean scores. For a proportional shock, each affected observed target must be positive because the direction of a proportional change on negative scales is ambiguous. Use an additive shock for signed series or scales such as Celsius.

Outages refit only the live models against the same final origins and pre-issue cutoffs. The masked history is forward-filled from the last earlier available measurement. Scoring uses the original observations. New forecasts use the frozen clean calibration radii. Failed fits and unavailable intervals appear in the evidence.

MAE, signed error, empirical coverage, interval width, and Winkler score use the matched clean and exploratory folds. Relative degradation is undefined at zero clean MAE. The frozen +25% deterioration tolerance is shown for context. The experiments provide conditional empirical evidence about specified disturbances. They supply neither estimates of event probability nor causal predictions. [Frozen benchmark methods](STATISTICAL_METHODS.md) · [Live execution limits](CUSTOM_ANALYSIS.md)
