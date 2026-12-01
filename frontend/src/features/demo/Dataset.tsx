import type { BaselineRun } from "../../api/baseline";
import { dateUtc } from "./format";
import { BenchFindings, demoSteps } from "./DemoGuide";

const eiaDocumentation = "https://www.eia.gov/electricity/930-content/about.html";
const precomputedDemo = import.meta.env.VITE_GHOSTFORECAST_DEMO_MODE === "precomputed";

export default function Dataset({ run, busy, error, onRun, onGuide, customEnabled }: {
  run: BaselineRun | null;
  busy: boolean;
  error: string | null;
  onRun: () => void;
  onGuide: () => void;
  customEnabled: boolean;
}) {
  return (
    <>
      <header className="demo-intro">
        <h1 tabIndex={-1}>Break your forecasts<br /> before reality does.</h1>
        <p>Test how electricity demand forecasts hold up when demand jumps or historical data goes missing. Compare accuracy and prediction intervals, then inspect the forecasts behind every result.</p>
        <div className="product-actions">
          <button className="button button-primary" type="button" disabled={busy} onClick={onGuide}>
            {busy ? "Preparing the demo…" : "Start guided demo"}
          </button>
          <a className="button" href="#methodology">Read the methodology</a>
        </div>
        <ol className="demo-sequence" aria-label="Guided demo steps">
          {demoSteps.map((step) => <li key={step.id}>{step.label}</li>)}
        </ol>
      </header>
      <BenchFindings />
      <div className="demo-setup">
      <section className="panel dataset-panel" aria-labelledby="series-title">
        <h2 id="series-title">New England hourly electricity demand</h2>
        <p className="secondary">EIA-930 actual demand for ISO New England, in MW.</p>
        <dl className="dataset-facts">
          <div><dt>Source</dt><dd><a href={run?.dataset.source_url ?? eiaDocumentation}>U.S. Energy Information Administration</a></dd></div>
          <div><dt>Models</dt><dd>Seasonal Naive (weekly), AutoETS, AutoARIMA, LightGBM</dd></div>
          <div><dt>Evaluation</dt><dd>Daily UTC origins, 24-hour horizon</dd></div>
          <div><dt>Data vintage</dt><dd>{run ? dateUtc(run.dataset.retrieved_at) : "Verified when the run loads"}</dd></div>
        </dl>
        <p className="run-note">Retrospective snapshot with an assumed one-hour publication lag. EIA may have revised values after their original publication.</p>
        <p className="run-note">{precomputedDemo
          ? <><strong>Precomputed demo.</strong> The fixed electricity benchmark loads verified, saved results.</>
          : <><strong>Local development.</strong> The fixed electricity benchmark can fit missing local model runs.</>}</p>
        {run && <p className="checksum"><span>Fixture SHA-256</span> <code>{run.dataset.sha256}</code></p>}
        {error && (
          <div className="error-panel" role="alert">
            <p>{error}</p>
            <p>{precomputedDemo ? "Retry once the demo service is ready. Saved results may take a moment to load after a restart."
              : "For a fixture error, run the electricity setup check described in the project README."}</p>
          </div>
        )}
        <div className="dataset-actions">
          <button className="button" type="button" disabled={busy} onClick={onRun}>
            {busy ? "Preparing baseline…" : error ? "Retry baseline" : precomputedDemo ? "View saved baseline" : "Run baseline"}
          </button>
          {run && <a className="button" href="#backtest">View Backtest</a>}
        </div>
        <p className="sr-only" role="status">{busy ? "Running baseline." : run ? "Baseline ready." : ""}</p>
      </section>
      <section className="panel modes-panel" aria-labelledby="modes-heading">
        <h2 id="modes-heading">Ways to use GhostForecast</h2>
        <dl>
          <div><dt>Precomputed demo</dt><dd>Compare four models on one fixed electricity benchmark.</dd></div>
          <div><dt>Exploratory scenario</dt><dd>Confirm a new stress experiment on saved forecasts. Results stay separate from the benchmark.</dd></div>
          <div><dt>Live CSV analysis</dt><dd>Fit Seasonal Naive and LightGBM on your hourly series in the optional live profile.</dd></div>
        </dl>
        <div className="product-actions">
          <a className="button" href="#explore">Open scenario explorer</a>
          {customEnabled && <a className="button" href="#custom">Open custom analysis</a>}
        </div>
      </section>
      </div>
    </>
  );
}
