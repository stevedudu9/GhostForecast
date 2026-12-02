import type { ReactNode } from "react";
import type { BaselineRun, ModelId } from "../../api/baseline";
import type { EvaluatedModel, ModelEntries } from "../../api/modelComparison";
import FoldPicker from "./FoldPicker";
import ForecastChart from "./ForecastChart";
import ModelComparison, { failureInfo, ModelPicker } from "./ModelComparison";
import { dateUtc, metric, number, timeUtc } from "./format";

export default function Backtest({ baseline, entries, model, setModel, retry, foldIndex, setFoldIndex }: {
  baseline: BaselineRun;
  entries: ModelEntries<EvaluatedModel>;
  model: ModelId;
  setModel: (model: ModelId) => void;
  retry: (model: ModelId) => void;
  foldIndex: number;
  setFoldIndex: (index: number) => void;
}) {
  const selected = entries[model];
  const run = selected?.kind === "loaded" ? selected.result.run : null;
  const comparison = <ModelComparison kind="clean" entries={entries} retry={retry} />;
  return (
    <>
      <header className="screen-heading backtest-heading">
        <div>
          <h1 tabIndex={-1}>Backtest</h1>
          <p>Compare each day’s forecast with the demand that followed.</p>
        </div>
        <div className="run-settings">
          <ModelPicker model={model} onChange={setModel} />
          <dl><div><dt>Horizon</dt><dd>{baseline.config.horizon_hours} hours</dd></div></dl>
        </div>
      </header>
      <p className="backtest-method">Retrospective snapshot · assumed {baseline.config.availability_lag_hours}-hour publication lag. Original release vintages are unavailable. <a href="#methodology">Metric guide</a></p>
      {run ? <BacktestEvidence run={run} foldIndex={foldIndex} setFoldIndex={setFoldIndex} comparison={comparison} /> : <>
        {comparison}
        <section className="panel empty-backtest" aria-label="Selected model result">
          <p role="status">{selected?.kind === "running" ? "Preparing the selected model’s result…" : selected?.kind === "error"
            ? selected.message : failureInfo(selected?.kind === "loaded" ? selected.result.execution : undefined)}</p>
        </section>
      </>}
    </>
  );
}

function BacktestEvidence({ run, foldIndex, setFoldIndex, comparison }: {
  run: BaselineRun;
  foldIndex: number;
  setFoldIndex: (index: number) => void;
  comparison: ReactNode;
}) {
  const fold = run.folds[foldIndex];
  const firstIssue = run.folds[0].issue_at;
  const lastIssue = run.folds[run.folds.length - 1].issue_at;
  const method = {
    seasonal_naive: `Weekly Seasonal Naive repeats demand recorded ${run.config.season_hours} hours earlier.`,
    auto_ets: "AutoETS refits on the available history with a fixed 24-hour seasonal period.",
    auto_arima: "AutoARIMA refits on the available history with a fixed 24-hour seasonal period.",
    lightgbm: "LightGBM fits one direct model per fold. Each lead uses the same demand cutoff and its own known calendar features.",
    chronos_bolt: "Amazon Chronos-Bolt Small uses up to 2,048 available hours and predicts the median. Intervals use GhostForecast’s separate clean calibration.",
  }[run.config.model_id];

  return (
    <>
      <dl className="metric-strip" aria-label="Full-run metrics">
        <div className="panel metric-card metric-primary">
          <dt><a href="#methodology" title="Mean absolute error">Pooled MAE</a> ({run.dataset.unit})</dt><dd>{metric(run.summary.mae_mw)}</dd>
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

      <ForecastChart key={`${run.run_id}:${fold.issue_at}`} fold={fold} unit={run.dataset.unit}
        intervals={{ model: run.config.model_id, scenarioId: "clean", pointRunId: run.run_id }} />

      <details className="panel exact-values">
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

      {comparison}

      <details className="panel provenance">
        <summary>Data and method</summary>
        <p><a href={run.dataset.source_url}>EIA-930 New England actual demand</a> · Snapshot retrieved {dateUtc(run.dataset.retrieved_at)}.</p>
        <p>{method} The pooled MAE uses all scored forecast rows.</p>
        <p className="checksum"><span>Run ID</span> <code>{run.run_id}</code></p>
        <p className="checksum"><span>Fixture SHA-256</span> <code>{run.dataset.sha256}</code></p>
      </details>
    </>
  );
}
