# Kiroween 2026 submission readiness

The separate Chronos feature branch extends the locally verified candidate. Public `main` and Render remain on `1aad3cb7badca8101dec302019cf5b7c98397e09`. Codex implemented this branch. Kiro’s original vulnerability-search contribution at `432664d` and its tracked specifications are preserved. [Chronos comparison, limitations and provenance](CHRONOS.md)

**Category** · Frankenstein. GhostForecast combines time-series model evaluation, controlled fault injection, conformal interval scoring, and a deterministic evidence Investigator in one application.

**Deadline** · 4 December 2026 at 2:00 p.m. PST, or 5 December at 6:00 a.m. MYT. The rules require a working app built using Kiro. Judges may disqualify an entry with insufficient Kiro use. [Kiroween 2026 official rules](https://kiroween.devpost.com/rules)

| Requirement | Current record |
| --- | --- |
| Working application and free judging access | A demo-only release candidate builds from this checkout. The hosted link points to a previous build. Review the remaining [base-image advisories](RELEASE_SECURITY.md) before authorizing publication. Check the deployed revision, rehearse without credentials, and maintain judge access throughout judging. |
| Public licensed GitHub repository | GitHub reports `stevedudu9/GhostForecast` as public, with the MIT license and default branch `main`. The verified public commit is `1aad3cb7badca8101dec302019cf5b7c98397e09`. The local five-model candidate includes screenshots, setup instructions and its checked-in evidence archive. Publish only after owner approval. |
| Root `.kiro/` and actual development with Kiro | GitHub has the root `.kiro/` directory. The candidate retains 16 tracked Kiro spec and steering files. Codex developed the original application and prepared this production release. **Kiro designed and implemented milestone 7 at `432664d`**, including the three-part spec, grid scorer, threshold and property-based tests, API and Investigator integration, and search UI. The Kiro spec and tasks are preserved. [Kiro contribution record](../.kiro/specs/vulnerability-search/tasks.md) |
| English project description and walkthrough | The README describes the application, workflow, scope and evidence. Adapt it for the submission form and identify the Frankenstein category. |
| Public YouTube demo under three minutes | Recording and upload are pending. Show the working interface and use cleared audio and visuals. |
| Originality, permissions and eligibility | Confirm the entrant’s eligibility and ownership, disclose any pre-existing work as required, and preserve upstream code and EIA data attribution. Confirm any bonus prize separately. |

The four-model public release passed 210 regression tests and verified 140 default search cells. The Chronos candidate passed 222 tests and independently replayed 175 default cells, including 15 frozen preset cells. Both Docker profiles passed local browser checks at 390 and 1,440 px, with no Axe violations in the checked screens. The demo resolved 119 benchmark links and 27 search-cell links. [Render Free-equivalent performance](DEPLOYMENT.md#vulnerability-search-in-production)

## Recording outline

| Elapsed | Show |
| --- | --- |
| 0:00–0:25 | Explain the forecasting problem and start the guided demo from Dataset. |
| 0:25–0:55 | Compare models in Backtest and inspect a fold. |
| 0:55–1:25 | Run a +25% outcome shock and describe what the test changes. |
| 1:25–1:55 | Open the six-hour outage in Survival matrix. Compare absolute MAE and interval coverage. |
| 1:55–2:20 | Use the Investigator and open a source cell. Explain the deterministic mode. |
| 2:20–2:45 | Open Vulnerability search, run the default grid, show the smallest tested breach and follow its Investigator evidence link. The default grid does not flag a non-monotone tolerance profile. |
| 2:45–2:55 | State the retrospective publication-lag assumption and show where to read limitations. |

[README](../README.md) · [Manual deployment and rollback](DEPLOYMENT.md) · [Statistical methods](STATISTICAL_METHODS.md)
