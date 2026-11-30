import type { BaselineRun } from "../../api/baseline";
import { dateUtc } from "./format";

const eiaDocumentation = "https://www.eia.gov/electricity/930-content/about.html";
const precomputedDemo = import.meta.env.VITE_GHOSTFORECAST_DEMO_MODE === "precomputed";

export default function Dataset({ run, busy, error, onRun, customEnabled }: {
  run: BaselineRun | null;
  busy: boolean;
  error: string | null;
  onRun: () => void;
  customEnabled: boolean;
}) {
  return (
    <>
      <header className="screen-heading">
        <div>
          <h1 tabIndex={-1}>Dataset</h1>
          <p>Break your forecasts before reality does.</p>
        </div>
      </header>
      <section className="panel dataset-panel" aria-labelledby="series-title">
        <p className="selected-text"><span aria-hidden="true">●</span> Selected demo series</p>
        <h2 id="series-title">New England hourly electricity demand</h2>
        <p className="secondary">EIA-930 actual demand for ISO New England, in MW.</p>
        <dl className="dataset-facts">
          <div><dt>Source</dt><dd><a href={run?.dataset.source_url ?? eiaDocumentation}>U.S. Energy Information Administration</a></dd></div>
          <div><dt>Models</dt><dd>Seasonal Naive (weekly), AutoETS, AutoARIMA, LightGBM</dd></div>
          <div><dt>Evaluation</dt><dd>Daily UTC origins, 24-hour horizon</dd></div>
          <div><dt>Data vintage</dt><dd>{run ? dateUtc(run.dataset.retrieved_at) : "Verified when the run loads"}</dd></div>
        </dl>
        <p className="run-note">Retrospective snapshot with an assumed one-hour publication lag. EIA may have revised values after their original publication.</p>
        {precomputedDemo && <p className="run-note"><strong>Precomputed demo.</strong> Run baseline opens saved results for this fixed dataset. Live custom-dataset analysis is a future feature.</p>}
        {run && <p className="checksum"><span>Fixture SHA-256</span> <code>{run.dataset.sha256}</code></p>}
        {error && (
          <div className="error-panel" role="alert">
            <p>{error}</p>
            <p>For a fixture error, follow the electricity demo setup in the project README and check it with <code>python scripts/prepare_electricity.py --check</code>.</p>
          </div>
        )}
        <div className="dataset-actions">
          <button className="button button-primary" type="button" disabled={busy} onClick={onRun}>
            {busy ? "Running baseline…" : error ? "Retry" : "Run baseline"}
          </button>
          {run && <a className="button" href="#backtest">View Backtest</a>}
        </div>
        <p className="sr-only" role="status">{busy ? "Running baseline." : run ? "Baseline ready." : ""}</p>
      </section>
      {customEnabled && <section className="panel dataset-panel custom-entry" aria-labelledby="custom-entry-heading">
        <h2 id="custom-entry-heading">Use your own hourly data</h2>
        <p className="secondary">Run Seasonal Naive and LightGBM on a local CSV.</p>
        <a className="button" href="#custom">Open custom analysis</a>
      </section>}
    </>
  );
}
