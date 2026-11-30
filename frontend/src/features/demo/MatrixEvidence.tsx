import { useEffect, useState } from "react";
import { fetchSurvivalEvidence, scenarioFamilies, type MatrixCell, type MatrixEvidenceResponse, type MatrixScenario } from "../../api/survival";
import type { ModelId } from "../../api/baseline";
import FoldPicker from "./FoldPicker";
import ForecastChart from "./ForecastChart";
import { duration } from "./ModelComparison";
import { metric, number, signedMetric, timeUtc } from "./format";

function EvidenceValues({ evidence, unit, model, foldIndex, setFoldIndex }: {
  evidence: MatrixEvidenceResponse;
  unit: string;
  model: ModelId;
  foldIndex: number;
  setFoldIndex: (index: number) => void;
}) {
  const { run, cell } = evidence;
  if (!run || !cell.scores) return null;
  const { scores } = cell;
  const fold = run.folds[foldIndex];
  const outage = "history" in fold;
  const shock = "comparison" in fold && !("history" in fold);
  const peerFold = evidence.peer_fold_mae_mw[foldIndex];
  const fillRows = outage ? fold.history.filter((point) => point.masked) : [];
  const shockRows = shock ? fold.points.filter((point) => point.target_changed) : [];
  const affectedFirst = fillRows[0]?.timestamp_at ?? shockRows[0]?.target_at;
  const affectedLast = fillRows.at(-1)?.timestamp_at ?? shockRows.at(-1)?.target_at;
  const tolerance = scores.within_tolerance === null ? null : (
    scores.within_tolerance ? "Within tolerance" : "Exceeds tolerance"
  );

  return <>
    <dl className="matrix-evidence-stats">
      <div><dt>Clean MAE</dt><dd>{metric(scores.clean_mae_mw)} {unit}</dd></div>
      <div><dt>Selected MAE</dt><dd>{metric(scores.mae_mw)} {unit}</dd></div>
      <div><dt>Change in MAE</dt><dd>{signedMetric(scores.mae_change_mw)} {unit}
        {scores.degradation_percent === null ? "" : ` (${signedMetric(scores.degradation_percent)}%)`}</dd></div>
      <div><dt>Seasonal Naive on matched scores</dt><dd>{evidence.peer_mae_mw === null ? "Unavailable" : `${metric(evidence.peer_mae_mw)} ${unit}`}</dd></div>
    </dl>
    <p className="secondary matrix-evidence-note">{number(cell.score_count)} matched scores. Model evaluation {cell.evaluation_ms === null ? "unavailable" : duration(cell.evaluation_ms)}.
      {cell.scoring_ms !== null && ` Scenario scoring ${duration(cell.scoring_ms)}.`}
      {tolerance && ` ${tolerance} on the full run.`}</p>
    {cell.warnings.length > 0 && <details className="matrix-evidence-note">
      <summary>Fit warnings ({cell.warnings.length})</summary><ul>{cell.warnings.map((warning) => <li key={warning}>{warning}</li>)}</ul>
    </details>}
    {"window_summary" in run && !evidence.scenario.is_control && <p className="secondary matrix-evidence-note">
      Across leads {run.config.first_affected_lead}–{run.config.last_affected_lead} only, clean MAE is {metric(run.window_summary.clean_mae_mw)} {unit}
      {" "}and stressed MAE is {metric(run.window_summary.stressed_mae_mw)} {unit} over {number(run.window_summary.score_count)} matched scores.
    </p>}
    <FoldPicker folds={run.folds} foldIndex={foldIndex} setFoldIndex={setFoldIndex}>
      <div><dt>Clean MAE</dt><dd>{metric("comparison" in fold ? fold.comparison.clean_mae_mw : fold.mae_mw)} {unit}</dd></div>
      <div><dt>Selected MAE</dt><dd>{metric("comparison" in fold ? fold.comparison.stressed_mae_mw : fold.mae_mw)} {unit}</dd></div>
      {peerFold !== undefined && <div><dt>Seasonal Naive</dt><dd>{metric(peerFold)} {unit}</dd></div>}
    </FoldPicker>
    <p className="secondary matrix-evidence-note">{outage ? "Both forecasts score against the original observed demand."
      : shock ? "The forecast stays fixed. Simulated demand is used for scoring on affected leads." : "The forecast scores against observed demand."}
      {affectedFirst && affectedLast
        ? ` ${outage ? "Historical gap" : "Affected targets"}: ${timeUtc(affectedFirst)} – ${timeUtc(affectedLast)} UTC.`
        : evidence.scenario.family !== "clean" ? " The zero-stress control has no affected hours." : ""}
      {outage && fillRows.length > 0 && ` Filled from ${timeUtc(fold.history[0].timestamp_at)} UTC (${number(fold.history[0].input_mw)} ${unit}).`}</p>
    <ForecastChart key={`${run.run_id}:${fold.issue_at}`} fold={fold} unit={unit}
      intervals={{ model, scenarioId: evidence.scenario.id, pointRunId: run.run_id }} />
    <details className="panel exact-values">
      <summary>Exact values <span>Fold {foldIndex + 1}</span></summary>
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Exact matrix fold values, scrollable">
        <table>
          <thead><tr><th scope="col">Hour ending (UTC)</th><th scope="col">Lead</th><th scope="col">Observed demand ({unit})</th>
            <th scope="col">{outage ? "Clean forecast" : "Forecast"} ({unit})</th>
            {outage && <th scope="col">Forecast from corrupted inputs ({unit})</th>}
            {shock && <th scope="col">Simulated scoring target ({unit})</th>}</tr></thead>
          <tbody>{fold.points.map((point) => (
            <tr key={point.target_at}><th scope="row">{timeUtc(point.target_at)}</th><td>{point.lead_hour}</td>
              <td>{number(point.actual_mw)}</td><td>{metric(point.forecast_mw)}</td>
              {"corrupted_forecast_mw" in point && <td>{metric(point.corrupted_forecast_mw)}</td>}
              {"simulated_target_mw" in point && <td className={point.target_changed ? "simulated-value" : undefined}>{metric(point.simulated_target_mw)}</td>}
            </tr>
          ))}</tbody>
        </table>
      </div>
    </details>
  </>;
}

export default function MatrixEvidence({ model, label, scenario, issue, initial, expected, unit, onClose }: {
  model: ModelId;
  label: string;
  scenario: MatrixScenario;
  issue?: string;
  initial: MatrixCell;
  expected: number;
  unit: string;
  onClose: () => void;
}) {
  const [result, setResult] = useState<MatrixEvidenceResponse | null>(null);
  const [foldIndex, setFoldIndex] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (initial.status !== "ready") return;
    const request = new AbortController();
    const signal = AbortSignal.any([request.signal, AbortSignal.timeout(20_000)]);
    void fetchSurvivalEvidence(model, scenario.id, signal).then((loaded) => {
      if (!request.signal.aborted) {
        if (!loaded.run || loaded.run.run_id !== initial.run_id) {
          throw new Error("The saved run no longer matches this evidence. Refresh the matrix and try again.");
        }
        const index = issue ? loaded.run.folds.findIndex((fold) => Date.parse(fold.issue_at) === Date.parse(issue))
          : loaded.run.folds.length - 1;
        if (index < 0) throw new Error("The referenced UTC fold is unavailable in this saved run.");
        setFoldIndex(index);
        setResult(loaded);
      }
    }).catch((reason: unknown) => {
      if (!request.signal.aborted) setError(reason instanceof Error ? reason.message : "Unable to load fold evidence.");
    });
    return () => request.abort();
  }, [model, scenario.id, initial.status, initial.run_id, issue, attempt]);

  const cell = result?.cell ?? initial;
  return (
    <section id="matrix-evidence" className="matrix-evidence" aria-labelledby="matrix-evidence-heading">
      <header className="panel matrix-evidence-header">
        <div><h2 id="matrix-evidence-heading" tabIndex={-1}>{label} evidence</h2>
          <p className="secondary">{scenarioFamilies[scenario.family]} · {scenario.label}</p></div>
        <div className="matrix-evidence-actions">
          <a className="button" href={`#investigator?${new URLSearchParams({ model, scenario: scenario.id })}`}>Audit this result</a>
          <button className="button" type="button" onClick={onClose}>Close evidence</button>
        </div>
      </header>
      {cell.status !== "ready" ? (
        <div className="panel matrix-evidence-message" role="status">
          <p><strong>{cell.status === "not_run" ? "Not run" : "Unavailable"}</strong> · {number(cell.score_count)} of {number(expected)} scores</p>
          {cell.reason && <p>{cell.reason}</p>}
          {cell.failed_issue_at && <p>Failed issue {timeUtc(cell.failed_issue_at)} UTC.</p>}
          {cell.warnings.map((warning) => <p key={warning}>{warning}</p>)}
          <a href={scenario.family === "historical_outage" ? "#stress" : "#dataset"}>
            {scenario.family === "historical_outage" ? "Open Stress test" : "Open Dataset"}
          </a>
        </div>
      ) : error ? (
        <div className="panel matrix-evidence-message"><p role="alert">{error}</p>
          <button className="button" type="button" onClick={() => { setError(null); setAttempt(attempt + 1); }}>Retry evidence</button></div>
      ) : result ? <EvidenceValues evidence={result} unit={unit} model={model} foldIndex={foldIndex} setFoldIndex={setFoldIndex} />
        : <p className="panel matrix-evidence-message" role="status">Loading fold evidence…</p>}
    </section>
  );
}
