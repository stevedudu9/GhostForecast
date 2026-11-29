# Historical input outage benchmark v1

Freeze these presets before evaluating any historical outage. For each UTC issue time `c`, the last available observation is `c - 1h` under the existing retrospective publication-lag assumption. All four models use the same damaged input snapshot for a given fold and preset.

| Preset | Missing observations in each fold | Forward-fill donor |
| --- | --- | --- |
| `none` | None (0 h) | None |
| `recent_6h` | `c - 6h` through `c - 1h`, inclusive | `c - 7h` |
| `recent_24h` | `c - 24h` through `c - 1h`, inclusive | `c - 25h` |
| `weekly_reference_24h` | `c - 167h` through `c - 144h`, inclusive | `c - 168h` |

Weekly Seasonal Naive reads `c + h - 168h` for each scored lead `h = 1…24`. The weekly-reference preset masks this entire dependency window. Its dates were derived from the declared forecast rule. The other models receive exactly the same outage. The recent presets leave those particular weekly references available.

Copy each fold's available history, mask the preset block and fill that block using the last observed value strictly before it. Keep subsequent available observations untouched. If the donor is unavailable or invalid, mark the complete model/preset result unavailable at that fold and report how many earlier points completed. Apply this policy once before generating training or forecast features, and run each fold independently from its clean snapshot. Fit from the affected prefix and use the same adapter, model settings and forecast strategy as the clean benchmark. The zero-hour control reuses the clean forecasts for the identical prefix and records zero refitting time.

Score the clean and regenerated predictions against the original observed demand for the same 28 origins and 24 leads per origin. Pool 672 absolute errors to compute MAE and 672 signed errors (forecast minus observed) to compute mean forecast error. Relative degradation is `100 × (outage MAE − clean MAE) / clean MAE`, with an undefined result when clean MAE is zero. Keep the existing 25% tolerance. Compare unrounded values and round only for display. Report cold model evaluation time separately from scoring time and disclose fit warnings and failed folds. Cache generated comparisons by their clean run identity and versioned outage configuration.

This experiment simulates missing historical inputs under a defined recovery policy. Its scores describe benchmark sensitivity. The EIA snapshot is revised data and provides no historical publication vintages. The one-hour input cutoff is an assumption carried forward from the clean benchmark.
