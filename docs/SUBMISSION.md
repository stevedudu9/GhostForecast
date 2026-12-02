# Kiroween 2026 submission readiness

The five-model submission includes the verified Chronos integration from `692db2a5171b8413403633041d832400a5cd920c`. Chronos-Bolt Small had the lowest clean MAE on this benchmark (676.44 MW) and the lowest worst-case MAE across the five frozen nonzero presets (1,611.04 MW). During the six-hour input outage its nominal 90% intervals covered 40.77% of targets. Pretraining-data overlap is unknown. The public demo operates on precomputed forecasts. [Chronos comparison, limitations and provenance](CHRONOS.md)

**Category** · Frankenstein. GhostForecast combines time-series model evaluation, controlled fault injection, conformal interval scoring, and a deterministic evidence Investigator in one application.

**Deadline** · 4 December 2026 at 2:00 p.m. PST, or 5 December at 6:00 a.m. MYT. The rules require a working app built using Kiro. Judges may disqualify an entry with insufficient Kiro use. [Kiroween 2026 official rules](https://kiroween.devpost.com/rules)

| Requirement | Current record |
| --- | --- |
| Working application and free judging access | The five-model demo builds from this checkout. Confirm the serving revision with the [deployment smoke checks](DEPLOYMENT.md#deploy-on-render-free) before entering the [public demo URL](https://ghostforecast-demo.onrender.com/) on Devpost. Keep the service available throughout judging. |
| Public licensed GitHub repository | `stevedudu9/GhostForecast` is public, with the MIT license and default branch `main`. This submission includes screenshots, setup instructions, and a verified release archive. The four-model rollback commit is `1aad3cb7badca8101dec302019cf5b7c98397e09`. [GitHub repository](https://github.com/stevedudu9/GhostForecast) |
| Root `.kiro/` and actual development with Kiro | GitHub has the root `.kiro/` directory. The candidate retains 16 tracked Kiro spec and steering files. Codex developed the original application and prepared this production release. **Kiro designed and implemented milestone 7 at `432664d`**, including the three-part spec, grid scorer, threshold and property-based tests, API and Investigator integration, and search UI. The Kiro spec and tasks are preserved. [Kiro contribution record](../.kiro/specs/vulnerability-search/tasks.md) |
| English project description and walkthrough | The README describes the application, workflow, scope and evidence. Adapt it for the submission form and identify the Frankenstein category. |
| Public YouTube demo under three minutes | The [updated 2:53 narration](GhostForecast_Narration.txt) follows the five-model evidence. Recording or editing to match the narration and a public YouTube upload remain submission steps. |
| Originality, permissions and eligibility | Confirm the entrant’s eligibility and ownership, disclose any pre-existing work as required, and preserve upstream code and EIA data attribution. Confirm any bonus prize separately. |

The four-model public release passed 210 regression tests and verified 140 default search cells. The Chronos candidate passed 222 tests and independently replayed 175 default cells, including 15 frozen preset cells. Both Docker profiles passed local browser checks at 390 and 1,440 px, with no Axe violations in the checked screens. The demo resolved 119 benchmark links and 27 search-cell links. [Render Free-equivalent performance](DEPLOYMENT.md#vulnerability-search-in-production)

## Recording outline

| Elapsed | Show |
| --- | --- |
| 0:00–0:38 | Open Dataset and Backtest. Show the five model choices and matched scoring targets. |
| 0:38–1:26 | Compare Chronos clean and six-hour outage results, then open the Survival Matrix and one fold. |
| 1:26–2:21 | Run the default search, inspect the +5% Chronos breach and follow the deterministic Investigator evidence link. Disclose pretraining overlap and publication-lag limits. |
| 2:21–2:53 | Show Kiro’s commit and root specifications, credit Codex’s work, and close on the demo URL. |

[README](../README.md) · [Manual deployment and rollback](DEPLOYMENT.md) · [Statistical methods](STATISTICAL_METHODS.md)
