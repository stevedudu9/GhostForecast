# Investigator

Open **Investigator** and choose a question and recommendation priority. **Why did this model fail?** and **Can I trust my prediction intervals?** use the chosen model and scenario. The data-outage question defaults to minimizing the worst MAE across the frozen nonzero historical outages. **Audit this result** opens an audit from a Survival matrix cell. The audit is read-only and works on saved results even if no baseline has been opened in the session.

## Evidence and ranking

The endpoint uses the same Survival matrix and saved point, interval, and fold evidence as the existing screens. A cell cites the model, scenario and point run ID, with the UTC issue when a claim refers to one fold. Interval evidence also records the calibration run ID and residual count. Open the links to inspect the matching result. A stale run or unknown issue produces an explicit missing-evidence state.

| Question or priority | Decision rule |
| --- | --- |
| Clean accuracy | Minimize clean pooled MAE. |
| Worst-case stressed accuracy | Minimize each model's maximum pooled MAE over all matched nonzero presets. For the outage question, use the historical-outage subset. |
| Uncertainty reliability | Minimize the largest coverage deficit across clean and every nonzero preset. Compare mean Winkler score and width in the evidence. |
| Computational efficiency | Minimize recorded clean benchmark evaluation time on the benchmark machine. |
| Selected scenario | Minimize pooled MAE on the chosen matrix column. |
| Biggest forecasting vulnerability | Find the largest available relative deterioration from a model's own clean MAE. Report its absolute MAE and any missing comparisons. |
| Model failure | Show the selected cell's paired clean and stressed MAE, tolerance decision, and the fold with the highest absolute MAE. An outcome shock also shows the affected-lead MAE and counts simulated targets that moved closer to the unchanged forecasts. |

Rank using unrounded values and preserve exact ties. A missing result or mismatched calibration leaves the applicable comparison unavailable. A full-set priority requires all of its prescribed cells per model and discloses excluded models. Zero-stress controls remain inspectable and are excluded from robustness recommendations. Automated findings report each model's worst available stress by absolute MAE and distinguish incomplete grids, tolerance breaches, empirical coverage shortfalls, and signed mean errors. Clean bias findings also show how often the fold-level mean error had each sign.

Observed results, possible explanations, assumptions and recommendations have separate labels. A signed mean error can mask cancellations. A model with a small relative increase can still have high absolute MAE. A stress preset describes conditional sensitivity and supplies neither a causal explanation nor a real-world probability. The benchmark retains the retrospective release-lag convention and unchanged conformal protocol. Empirical interval coverage is limited by temporal dependence and distribution shift.

## API and provider boundary

`GET /api/v1/demo/investigator` accepts the bounded `question`, `priority`, `model`, `scenario` and `mode` query parameters. The response contains the resolved selection, answer, automated findings and an evidence map. Requests with unknown or duplicate parameters receive a validation error. The UI offers supported questions as guided choices.

The vulnerability question also accepts a `search_id` from **Open in Investigator**. Search findings link to the exact computed cell. If the cell matches a frozen preset, it also links to the archived Survival matrix evidence. An expired search ID shows an unavailable state and directs the user back to the grid. [Production cache and scoring limits](DEPLOYMENT.md#vulnerability-search-in-production)

The default mode is **Deterministic summary** and needs no API credentials. The optional server-side `ExplanationProvider` receives an allowlisted question ID and immutable, evidence-linked findings. It can select findings to prioritize by returning only a `finding_ids` array. The server checks the exact shape, IDs, bounds, and uniqueness, and renders its own verified sentences. Required findings stay visible. Provider failure or invalid output returns the deterministic order with a generic status message.

An approved adapter can be supplied through FastAPI's `app.state.investigator_provider` or Starlette's `create_app(..., investigator_provider=...)`. An adapter must enforce its own deadline and manage credentials in the server environment. The browser sends identifiers only. This release uses the deterministic mode by default.

The production image loads the verified matrix at startup and reads saved fold payloads for the requested audit. Codex implemented the original Investigator. Kiro implemented vulnerability-search findings and integration in `432664d`. Codex integrated and verified the production evidence links.
