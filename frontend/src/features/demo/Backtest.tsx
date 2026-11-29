import type { BaselineRun } from "../../api/baseline";
import FoldPicker from "./FoldPicker";
import ForecastChart from "./ForecastChart";
import { dateUtc, metric, number, timeUtc } from "./format";

export default function Backtest({ run, foldIndex, setFoldIndex }: {
  run: BaselineRun;
  foldIndex: number;
  setFoldIndex: (index: number) => void;
}) {
  const fold = run.folds[foldIndex];
  const firstIssue = run.folds[0].issue_at;
  const lastIssue = run.folds[run.folds.length - 1].issue_at;

  return (
    <>
      <header className="screen-heading backtest-heading">
        <div>
          <h1 tabIndex={-1}>Backtest</h1>
          <p>Rolling-origin evaluation on New England hourly electricity demand.</p>
        </div>
        <dl className="run-settings">
          <div><dt>Model</dt><dd>Seasonal Naive (weekly)</dd></div>
          <div><dt>Horizon</dt><dd>{run.config.horizon_hours} hours</dd></div>
        </dl>
      </header>
      <p className="backtest-method">Retrospective snapshot · assumed {run.config.availability_lag_hours}-hour publication lag. Original release vintages are unavailable.</p>

      <dl className="metric-strip" aria-label="Full-run metrics">
        <div className="panel metric-card metric-primary">
          <dt>Pooled MAE ({run.dataset.unit})</dt><dd>{metric(run.summary.mae_mw)}</dd>
        </div>
        <div className="panel metric-card">
          <dt>Scored forecasts</dt><dd>{number(run.summary.score_count)}</dd>
          <dd className="metric-note">{number(run.summary.fold_count)} daily folds</dd>
        </div>
        <div className="panel metric-card period-card">
          <dt>Evaluation period</dt><dd>{dateUtc(firstIssue)} – {dateUtc(lastIssue)}</dd>
          <dd className="metric-note">Daily issue dates, UTC</dd>
        </div>
      </dl>

      <FoldPicker folds={run.folds} foldIndex={foldIndex} setFoldIndex={setFoldIndex}>
        <div><dt>Fold MAE</dt><dd>{metric(fold.mae_mw)} {run.dataset.unit}</dd></div>
      </FoldPicker>

      <ForecastChart key={fold.issue_at} fold={fold} unit={run.dataset.unit} />

      <details open className="panel exact-values">
        <summary>Exact values <span>Fold {foldIndex + 1}</span></summary>
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Exact forecast values, scrollable">
          <table>
            <caption className="sr-only">Observed and forecast demand for fold {foldIndex + 1}, issue {timeUtc(fold.issue_at)} UTC</caption>
            <thead><tr><th scope="col">Hour ending (UTC)</th><th scope="col">Observed ({run.dataset.unit})</th>
              <th scope="col">Forecast ({run.dataset.unit})</th><th scope="col">Absolute error ({run.dataset.unit})</th></tr></thead>
            <tbody>
              {fold.points.map((point) => (
                <tr key={point.target_at}>
                  <th scope="row">{timeUtc(point.target_at)}</th>
                  <td>{number(point.actual_mw)}</td>
                  <td>{number(point.forecast_mw)}</td>
                  <td>{number(Math.abs(point.actual_mw - point.forecast_mw))}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>

      <details className="panel provenance">
        <summary>Data and method</summary>
        <p><a href={run.dataset.source_url}>EIA-930 New England actual demand</a> · Snapshot retrieved {dateUtc(run.dataset.retrieved_at)}.</p>
        <p>Weekly Seasonal Naive repeats the demand recorded {run.config.season_hours} hours earlier. The pooled MAE uses all scored forecast rows.</p>
        <p className="checksum"><span>Run ID</span> <code>{run.run_id}</code></p>
        <p className="checksum"><span>Fixture SHA-256</span> <code>{run.dataset.sha256}</code></p>
      </details>
    </>
  );
}
