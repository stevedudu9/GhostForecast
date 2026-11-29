import type { ModelId } from "../../api/baseline";
import type { HistoricalOutageRun, OutagePreset } from "../../api/historicalOutage";
import { outageLabel } from "../../api/historicalOutage";
import FoldPicker from "./FoldPicker";
import ForecastChart from "./ForecastChart";
import { metric, number, signedMetric, timeUtc } from "./format";

export default function OutageResults({ result, preset, unit, model, modelLabel, foldIndex, setFoldIndex }: {
  result: HistoricalOutageRun;
  preset: OutagePreset;
  unit: string;
  model: ModelId;
  modelLabel?: string;
  foldIndex: number;
  setFoldIndex: (index: number) => void;
}) {
  const fold = result.folds[foldIndex];
  const { summary, config } = result;
  const relative = summary.degradation_percent;
  const control = config.duration_hours === 0;

  return (
    <>
      <section className="panel stress-comparison" aria-labelledby="comparison-heading">
        <div className="comparison-heading">
          <div><h2 id="comparison-heading">Full-run comparison</h2>
            <p className="secondary">{modelLabel} · {number(summary.score_count)} matched scores over {number(result.fold_count)} daily folds</p></div>
          <p className="scenario-label">{outageLabel(config.preset)}</p>
        </div>
        {preset !== config.preset && <p className="secondary">Showing the last completed result.</p>}
        <dl className="comparison-metrics">
          <div><dt>Clean MAE ({unit})</dt><dd>{metric(summary.clean_mae_mw)}</dd></div>
          <div><dt>Outage MAE ({unit})</dt><dd>{metric(summary.stressed_mae_mw)}</dd></div>
          <div><dt>Change in MAE</dt><dd>{signedMetric(summary.mae_change_mw)} {unit} <span className="secondary">
            {relative === null ? "(percentage unavailable)" : `(${signedMetric(relative)}%)`}
          </span></dd></div>
          <div><dt>Inputs masked per fold</dt><dd>{number(config.duration_hours)}</dd></div>
        </dl>
        <p>Mean signed error was {signedMetric(result.clean_signed_errors.mean_forecast_error_mw)} {unit} clean and
          {" "}{signedMetric(result.corrupted_signed_errors.mean_forecast_error_mw)} {unit} after outage (forecast minus observed).</p>
        <p className="comparison-tolerance"><span className={result.within_tolerance ? "tolerance-pass" : "tolerance-fail"}>
          {result.within_tolerance ? "Within tolerance" : "Exceeds tolerance"}
        </span> <span className="secondary">Illustrative rule: outage MAE ≤ {config.mae_tolerance_multiplier} × clean MAE.</span></p>
      </section>
      <FoldPicker folds={result.folds} foldIndex={foldIndex} setFoldIndex={setFoldIndex}>
        <div><dt>Clean MAE</dt><dd>{metric(fold.comparison.clean_mae_mw)} {unit}</dd></div>
        <div><dt>Outage MAE</dt><dd>{metric(fold.comparison.stressed_mae_mw)} {unit}</dd></div>
      </FoldPicker>
      <p className="stress-chart-note">{control
        ? "Zero-hour control. The clean forecast is reused. Both scores use the original observed demand."
        : "Both forecasts are scored against the original observed demand. Open Available history to see the masked inputs and fill values."}</p>
      <ForecastChart key={`${result.run_id}:${fold.issue_at}`} fold={fold} unit={unit}
        intervals={{ model, scenarioId: `outage_${config.preset}`, pointRunId: result.run_id }} />
      <details className="panel exact-values">
        <summary>Available history <span>Fold {foldIndex + 1}</span></summary>
        {control ? <p className="history-note">The zero-hour control uses the complete available history.</p> : (
          <>
            <p className="history-note">Each masked hour receives the source observation from {timeUtc(fold.history[0].timestamp_at)} UTC,
              strictly before the outage window. This table shows the donor and the masked hours.</p>
            <div className="table-scroll" tabIndex={0} role="region" aria-label="Available history values, scrollable">
              <table>
                <thead><tr><th scope="col">Hour ending (UTC)</th><th scope="col">Original observation ({unit})</th>
                  <th scope="col">Input used ({unit})</th><th scope="col">Role</th></tr></thead>
                <tbody>{fold.history.map((point) => (
                  <tr key={point.timestamp_at}><th scope="row">{timeUtc(point.timestamp_at)}</th>
                    <td>{number(point.observed_mw)}</td><td>{number(point.input_mw)}</td><td>{point.masked ? "Forward-filled" : "Donor"}</td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          </>
        )}
      </details>
      <details className="panel exact-values" open>
        <summary>Exact values <span>Fold {foldIndex + 1}</span></summary>
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Exact outage forecast values, scrollable">
          <table>
            <thead><tr><th scope="col">Hour ending (UTC)</th><th scope="col">Lead</th><th scope="col">Observed demand ({unit})</th>
              <th scope="col">Clean forecast ({unit})</th><th scope="col">Forecast from corrupted inputs ({unit})</th></tr></thead>
            <tbody>{fold.points.map((point) => (
              <tr key={point.target_at}><th scope="row">{timeUtc(point.target_at)}</th><td>{point.lead_hour}</td>
                <td>{number(point.actual_mw)}</td><td>{number(point.forecast_mw)}</td><td>{number(point.corrupted_forecast_mw)}</td></tr>
            ))}</tbody>
          </table>
        </div>
      </details>
    </>
  );
}
