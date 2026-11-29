# Outcome shock design

## Frozen configuration

| Field | Version 1 |
| --- | --- |
| Scenario ID | `outcome_shock` |
| Severity choices | `0`, `10`, `25` percent |
| Scored leads adjusted | `7` through `12`, inclusive, on each fold |
| Target transformation | `observed demand × (100 + severity) / 100` on those leads |
| Baseline | The pinned weekly Seasonal Naive final evaluation. Same issue, cutoff, target timestamps, forecasts, and observations. |
| Metrics | Pooled clean and stressed MAE, signed MW change, and percentage change when clean MAE is positive. Default scope covers the full matched run. |
| Illustrative tolerance | `stressed MAE ≤ 1.25 × clean MAE`, applied to unrounded full-run scores |

The protocol is deterministic and uses no random draws. It leaves subsequent folds' histories unchanged. This is a sensitivity test against constructed outcomes. See the [statistical specification](../../../docs/STATISTICAL_METHODS.md#stress-scenarios) and [matrix decision rule](../../../docs/STATISTICAL_METHODS.md#survival-matrix-and-evidence).

## Data flow

```text
Pinned data → existing clean rolling-origin evaluator → immutable baseline run
→ simulated score targets on matched rows → paired MAE and signed changes
→ FastAPI outcome shock JSON → Stress test form, comparison, and fold evidence
```

`scenarios.py` creates frozen scenario records from one completed `BaselineRun`. It never calls the model or rewrites the fixture. Full-run and selected-fold comparisons use the same pairs. Affected-lead details use an identically matched subset. The API accepts a required `severity_percent` at `GET /api/v1/demo/outcome-shock`. FastAPI validates the preset, obtains the verified baseline through the existing fixture and evaluation path, and exposes a stable scenario ID derived from the baseline and versioned settings. Unsupported severities return `422`. Dataset errors retain the baseline error contract.

Stress test uses the workspace navigation and shared Plotly component. It requires an active baseline in the browser, matches the returned `baseline_run_id` to that run, and holds on to the completed result while the user edits the next preset. Compare against the clean trace on the same y-scale and show all scored targets in an accessible exact-values table. The zero case keeps the control traces and explicitly says no targets changed. See the [design system](../../../docs/DESIGN_SYSTEM.md) and [mobile reference](../../../docs/design/mobile-stress-test.png).

## Independent baseline review

Before scenario implementation, the pinned CSV digest and all 4,033 hourly timestamps were independently checked. A separate Decimal calculation matched each of the 672 baseline predictions and scoring targets by timestamp and reproduced the pooled MAE. API repeat calls returned an identical baseline identity and payload. The EIA snapshot still lacks verified as-of vintages. Retain the one-hour retrospective assumption and the unmodified baseline protocol.
