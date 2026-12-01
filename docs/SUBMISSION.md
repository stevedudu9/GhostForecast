# Kiroween 2026 submission readiness

**Category** · Frankenstein. GhostForecast combines time-series model evaluation, controlled fault injection, conformal interval scoring, and a deterministic evidence Investigator in one application.

**Deadline** · 4 December 2026 at 2:00 p.m. PST, or 5 December at 6:00 a.m. MYT. The rules require a working app built using Kiro. Judges may disqualify an entry with insufficient Kiro use. [Kiroween 2026 official rules](https://kiroween.devpost.com/rules)

| Requirement | Current record |
| --- | --- |
| Working application and free judging access | A demo-only release candidate builds from this checkout. The hosted link points to a previous build. Review the remaining [base-image advisories](DEPLOYMENT.md#build-and-run-locally) before authorizing publication. Check the deployed revision, rehearse without credentials, and maintain judge access throughout judging. |
| Public licensed GitHub repository | The local candidate contains the required application source, assets, install instructions, and MIT license. Verify that the public main branch shows the intended revision and that GitHub detects the license before submission. |
| Root `.kiro/` and actual development with Kiro | Specs and steering are tracked. Codex created the recorded implementation (milestones 1–6, release candidate at `3b9edb4`) and associated artifacts. **Kiro authored milestone 7 (vulnerability search)**: the three-part spec in `.kiro/specs/vulnerability-search/`, `backend/ghostforecast/vulnerability.py`, `backend/tests/test_vulnerability_search.py`, `frontend/src/api/vulnerabilitySearch.ts`, `frontend/src/features/demo/VulnerabilityPanel.tsx`, and additions to `api.py`, `investigator.py`, and `App.tsx`. 177 Pytest cases pass with 48 new vulnerability tests. TypeScript/Vite build passes with zero diagnostics. |
| English project description and walkthrough | The README describes the application, workflow, scope and evidence. Adapt it for the submission form and identify the Frankenstein category. |
| Public YouTube demo under three minutes | Recording and upload are pending. Show the working interface and use cleared audio and visuals. |
| Originality, permissions and eligibility | Confirm the entrant’s eligibility and ownership, disclose any pre-existing work as required, and preserve upstream code and EIA data attribution. Confirm any bonus prize separately. |

## Recording outline

| Elapsed | Show |
| --- | --- |
| 0:00–0:25 | Explain the forecasting problem and start the guided demo from Dataset. |
| 0:25–0:55 | Compare models in Backtest and inspect a fold. |
| 0:55–1:25 | Run a +25% outcome shock and describe what the test changes. |
| 1:25–1:55 | Open the six-hour outage in Survival matrix. Compare absolute MAE and interval coverage. |
| 1:55–2:20 | Use the Investigator and open a source cell. Explain the deterministic mode. |
| 2:20–2:45 | Open Vulnerability search (Kiro milestone). Run the default grid. Show the threshold finding, non-monotone flag, and the Investigator link. |
| 2:45–3:00 | Preview and confirm an exploratory scenario. State the retrospective publication-lag assumption and show where to read limitations. |

[README](../README.md) · [Manual deployment and rollback](DEPLOYMENT.md) · [Statistical methods](STATISTICAL_METHODS.md)
