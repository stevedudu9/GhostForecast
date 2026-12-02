import type { BaselineRun } from "../../api/baseline";
import { metric, number, dateUtc, timeUtc } from "./format";
import { BenchFindings } from "./DemoGuide";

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
  const lastFold = run?.folds.at(-1);
  const demand = lastFold?.points.map((point) => point.actual_mw);
  return (
    <>
      <div className="launch-layout">
        <header className="demo-intro">
          <p className="launch-label"><span aria-hidden="true" /> Forecast intelligence</p>
          <h1 tabIndex={-1}>Break your forecasts before reality does.</h1>
          <p className="launch-description">Find where forecasts break. Stress-test New England electricity demand models, compare their accuracy and uncertainty, then inspect the evidence.</p>
          <div className="product-actions">
            <button className="button button-primary" type="button" disabled={busy} onClick={onGuide}>
              {busy ? "Preparing the demo…" : "Launch Forecast Lab"}
            </button>
            <a className="button" href="#vulnerability">Search for weak points</a>
          </div>
          <p className="launch-meta">{precomputedDemo ? "Saved electricity benchmark" : "Local development benchmark"}<span aria-hidden="true">/</span> EIA-930, ISO New England</p>
        </header>
        <BenchFindings />
      </div>
      <div className="demo-setup">
      <section className="panel dataset-panel" aria-labelledby="series-title">
        <h2 id="series-title">New England hourly electricity demand</h2>
        <p className="secondary">The pinned EIA-930 actual-demand series for ISO New England.</p>
        <dl className="dataset-facts">
          <div><dt>Fixture range (UTC)</dt><dd>8 Jul – 23 Dec 2024</dd></div>
          <div><dt>Frequency and unit</dt><dd>Hourly, megawatts (MW)</dd></div>
          <div><dt>Fixture validation</dt><dd>4,033 readings, no gaps or duplicate hours</dd></div>
          <div><dt>Evaluation</dt><dd>Daily UTC origins, {run?.config.horizon_hours ?? 24}-hour horizon</dd></div>
          <div><dt>Source</dt><dd><a href={run?.dataset.source_url ?? eiaDocumentation}>U.S. Energy Information Administration</a></dd></div>
          <div><dt>Data vintage</dt><dd>{run ? dateUtc(run.dataset.retrieved_at) : "Verified when the run loads"}</dd></div>
        </dl>
        {run && lastFold && demand?.length && <div className="dataset-preview">
          <strong>Latest evaluated fold</strong>
          <p>{timeUtc(lastFold.issue_at)} UTC · {number(demand.length)} observations · {metric(Math.min(...demand))}–{metric(Math.max(...demand))} {run.dataset.unit}</p>
        </div>}
        <details className="dataset-notes">
          <summary>Publication and validation details</summary>
          <p className="run-note">Retrospective snapshot with an assumed one-hour publication lag. EIA may have revised values after their original publication. No missing demand was imputed.</p>
          {run && <p className="checksum"><span>Fixture SHA-256</span> <code>{run.dataset.sha256}</code></p>}
        </details>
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
        <h2 id="modes-heading">Analysis modes</h2>
        <dl>
          <div><dt>{precomputedDemo ? "Precomputed demo" : "Local benchmark"}</dt><dd>{precomputedDemo ? "Compare five models, including Amazon Chronos-Bolt Small, on verified saved forecasts." : "Evaluate the pinned electricity benchmark. Chronos-Bolt needs its pinned checkpoint and optional CPU dependencies for local inference."}</dd></div>
          <div><dt>Exploratory scenario</dt><dd>Rescore saved forecasts with your own shock. Results stay separate from the benchmark.</dd></div>
          <div><dt>Local live CSV analysis</dt><dd>Fit Seasonal Naive and LightGBM on an hourly CSV using the optional live profile.</dd></div>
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
