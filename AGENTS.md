# GhostForecast implementation guide

Kiro is the primary implementation agent. This scaffold was prepared by Codex. Keep Kiro specs, steering, hooks, and the submission write-up faithful to actual Kiro work. Start with the first milestone in the [roadmap](docs/ROADMAP.md). Use the [architecture](docs/ARCHITECTURE.md) and [statistical methods](docs/STATISTICAL_METHODS.md) as the implementation contract. Update the docs for intentional contract changes.

## Forecast integrity

- Use chronological rolling-origin evaluation. Random train/test splits are prohibited. At each issue time, give model fitting, feature creation, imputation, and prediction only inputs already available under the specified timing contract. Split by time before doing any transformation that learns from the data.
- Run Seasonal Naive on the same scored origins and horizons as every challenger. Compare like with like, disclose denominators and failures, and leave failed results visibly unavailable.
- Apply simulated outcome shocks to held-out outcomes after forecasting. Apply historical-input corruption to a copy of the origin's available history before forecasting and score against untouched outcomes. Keep distributions, labels, and result payloads for these experiments explicit. Describe both modes as simulations and avoid causal claims.
- Set and record seeds for stochastic steps. Reuse scenario draws across models. Capture the dataset hash and resolved model, evaluation, and scenario settings. Derive metrics from predictions and scored outcomes. Hand-calculated test fixtures are for verification only.
- Keep calibration, tuning, and final scoring in separate chronological periods with matured labels. Fit every transform using the history available for that fold. Use the untouched final period for evaluation only.
- Ground every investigator claim in a computed evidence field. Render a deterministic evidence summary if an AI response is unavailable or fails validation. Keep investigator output outside the scoring path.

## Implementation and verification

- Use React, TypeScript, Vite, Tailwind CSS, and Plotly on the frontend. Keep statistical code in Python behind FastAPI. Use StatsForecast adapters for Seasonal Naive, AutoARIMA, and AutoETS and a LightGBM adapter when the milestone calls for it.
- Keep the first implementation local and bounded to one series, one baseline, and one fixed evaluation. Start with local files and a single API process. Defer database, authentication, job queues, and deployment infrastructure until an explicit need exists.
- Use Pytest for the hand-calculated baseline, folds, metric, and API contract. Use Hypothesis for cutoff and perturbation invariants. Verify the browser displays results from the real API and surfaces missing data or failures.
- Keep keys, tokens, `.env` files, virtual environments, raw data, and generated experiment outputs out of Git. The verified public demo ZIP and checksum are the only release files tracked so a hosted build can reproduce the demo from a checkout. Use shell environment variables for any approved credentials. Review actual `.kiro/` files for secrets before publishing them.
- Use repo-local dependencies. Obtain owner approval before creating a remote repository, installing global dependencies, or taking actions that incur costs.
