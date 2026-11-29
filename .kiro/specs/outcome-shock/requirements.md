# Outcome shock requirements

## R1. Frozen scenario and data isolation

1. When a user requests the outcome shock, the application shall accept only `0`, `10`, and `25` percent. Version 1 is frozen before its final scores are evaluated.
2. For each completed baseline fold, the application shall multiply the observed target by `1 + severity / 100` at leads 7 through 12, inclusive. Other leads retain their observed targets. The zero preset changes zero targets.
3. The application shall return observed demand, forecast, and simulated scoring target separately. The application shall preserve the original observations, forecasts, and fold identities.

## R2. Matched comparison

1. The application shall compute clean and stressed pooled MAE over the same origin/lead keys, using unrounded values. Expose scored and changed row counts. Any window-only comparison shall use the same six lead keys on both sides.
2. When clean MAE is positive, show `100 × (stressed MAE − clean MAE) / clean MAE`. When clean MAE is zero, return an unavailable percentage and retain the absolute difference.
3. Use the existing illustrative tolerance `stressed MAE ≤ 1.25 × clean MAE` on the full-run comparison. Do not tune it, the window, or severities from final scores.

## R3. API and Stress test

1. Expose a deterministic, read-only FastAPI result containing the frozen preset, baseline identity, aggregate metrics, and matched fold points. Reject an unsupported severity and preserve the existing missing or invalid fixture responses.
2. Provide the Stress test tab, native severity choices, an affected window, a scoring-target explanation, and a run action. Keep draft controls distinct from completed results and label the selected fold and aggregate scope explicitly.
3. In the chart and exact values, identify **Observed demand**, **Forecast**, and **Simulated scoring target**. The amber trace marks adjusted lead values. Show the zero preset as unchanged. Describe the result as a simulation and surface failure and retry states.
