import type { BaselineRun, ModelId } from "../../api/baseline";
import { outageLabel, outagePresets, type OutagePreset } from "../../api/historicalOutage";
import { modelChoices, type EvaluatedOutage, type EvaluatedShock, type ModelEntries } from "../../api/modelComparison";
import { severityLabel, shockSeverities, type MatchedComparison, type OutcomeShockRun, type ShockSeverity } from "../../api/outcomeShock";
import FoldPicker from "./FoldPicker";
import ForecastChart from "./ForecastChart";
import ModelComparison, { failureInfo, ModelPicker } from "./ModelComparison";
import OutageResults from "./OutageResults";
import { metric, number, signedMetric, timeUtc } from "./format";

function Change({ comparison, unit }: { comparison: MatchedComparison; unit: string }) {
  return <>{signedMetric(comparison.mae_change_mw)} {unit} <span className="secondary">
    {comparison.degradation_percent === null ? "(percentage unavailable)" : `(${signedMetric(comparison.degradation_percent)}%)`}
  </span></>;
}

export default function StressTest({
  baseline, result, model, setModel, entries, completedSeverity, severity, setSeverity, mode, setMode,
  outagePreset, setOutagePreset, outageEntries, completedOutage, busy, error, onRun, foldIndex, setFoldIndex,
  baselineBusy, baselineError, loadBaseline,
}: {
  baseline: BaselineRun | null;
  result: OutcomeShockRun | null;
  model: ModelId;
  setModel: (model: ModelId) => void;
  entries?: ModelEntries<EvaluatedShock>;
  completedSeverity?: ShockSeverity;
  severity: ShockSeverity;
  setSeverity: (severity: ShockSeverity) => void;
  mode: "outcome" | "outage";
  setMode: (mode: "outcome" | "outage") => void;
  outagePreset: OutagePreset;
  setOutagePreset: (preset: OutagePreset) => void;
  outageEntries?: ModelEntries<EvaluatedOutage>;
  completedOutage?: OutagePreset;
  busy: boolean;
  error: string | null;
  onRun: () => void;
  baselineBusy: boolean;
  baselineError: string | null;
  loadBaseline: () => void;
  foldIndex: number;
  setFoldIndex: (index: number) => void;
}) {
  const fold = result?.folds[foldIndex];
  const baselineFold = baseline?.folds[foldIndex];
  const firstAffectedLead = result?.config.first_affected_lead ?? 7;
  const lastAffectedLead = result?.config.last_affected_lead ?? 12;
  const affected = baselineFold?.points.filter((point) => (
    point.lead_hour >= firstAffectedLead && point.lead_hour <= lastAffectedLead
  ));
  const unit = baseline?.dataset.unit ?? "MW";
  const modelLabel = modelChoices.find((choice) => choice.id === model)?.label;
  const selected = entries?.[model];
  const diagnostics = selected?.kind === "loaded" ? selected.result.diagnostics : null;
  const selectedOutage = outageEntries?.[model];
  const outageResult = selectedOutage?.kind === "loaded" ? selectedOutage.result.outcome : null;
  const outage = outagePresets.find((option) => option.id === outagePreset) ?? outagePresets[0];
  const cutoff = baselineFold ? Date.parse(baselineFold.train_end_at) : null;
  const hoursBeforeCutoff = (hours: number) => timeUtc(new Date((cutoff ?? 0) - hours * 3_600_000).toISOString());

  return (
    <>
      <header className="screen-heading backtest-heading">
        <div><h1 tabIndex={-1}>Stress test</h1>
          <p>Run one controlled experiment and compare it with the same model’s clean result.</p></div>
        {baseline && <ModelPicker model={model} onChange={setModel} />}
      </header>
      {!baseline ? (
        <section className="panel empty-backtest" aria-label="Stress test setup">
          <p role="status">{baselineBusy ? "Preparing the clean baseline…" : "Load the clean baseline to compare it with a stress scenario."}</p>
          {baselineError && <p className="error-panel" role="alert">{baselineError}</p>}
          <button className="button button-primary" type="button" disabled={baselineBusy} onClick={loadBaseline}>
            {baselineError ? "Retry baseline" : "Load baseline"}
          </button>
        </section>
      ) : (
        <div className="stress-layout">
          <section className="panel scenario-panel" data-mode={mode} aria-labelledby="scenario-heading">
            <h2 id="scenario-heading">Stress scenario</h2>
            <fieldset className="severity-fieldset">
              <legend>Scenario type</legend>
              <div className="severity-options scenario-types">
                <label className="severity-option"><input type="radio" name="stress-mode" value="outcome" checked={mode === "outcome"}
                  disabled={busy} onChange={() => setMode("outcome")} /><span>Outcome shock</span></label>
                <label className="severity-option"><input type="radio" name="stress-mode" value="outage" checked={mode === "outage"}
                  disabled={busy} onChange={() => setMode("outage")} /><span>Historical input outage</span></label>
              </div>
            </fieldset>
            {mode === "outcome" ? <>
              <p className="scenario-explanation">Changes the scoring target. Keeps the forecast fixed.</p>
              <fieldset className="severity-fieldset">
                <legend>Demand increase</legend>
                <div className="severity-options">
                  {shockSeverities.map((option) => (
                    <label key={option} className="severity-option">
                      <input type="radio" name="shock-severity" checked={severity === option} disabled={busy} onChange={() => setSeverity(option)} />
                      <span>{severityLabel(option)}</span>
                    </label>
                  ))}
                </div>
              </fieldset>
              <dl className="scenario-facts">
                <div><dt>Affected leads</dt><dd>{severity === 0 ? "No hours changed" : `${firstAffectedLead}–${lastAffectedLead} on every fold`}</dd></div>
                {severity !== 0 && affected && affected.length > 0 && <div><dt>Selected fold window</dt>
                  <dd>{timeUtc(affected[0].target_at)} – {timeUtc(affected[affected.length - 1].target_at)} UTC</dd></div>}
                <div><dt>Scoring target</dt><dd>{severity === 0 ? "Observed demand (zero shock)" : "Simulated target at affected leads; observed elsewhere"}</dd></div>
              </dl>
            </> : <>
              <p className="scenario-explanation">Masks past inputs and regenerates the forecast. Scores against observed demand.</p>
              <div className="outage-picker">
                <label htmlFor="outage-preset">Outage window</label>
                <select id="outage-preset" value={outagePreset} disabled={busy}
                  onChange={(event) => setOutagePreset(event.target.value as OutagePreset)}>
                  {outagePresets.map((option) => <option key={option.id} value={option.id}>{option.label}</option>)}
                </select>
              </div>
              {outagePreset === "weekly_reference_24h" && <p className="secondary">Covers the prior-week hours Seasonal Naive uses for all 24 scored leads.</p>}
              <dl className="scenario-facts">
                <div><dt>Historical inputs</dt><dd>{outage.hours === 0 ? "No hours masked" : `${outage.hours} hours masked in each fold`}</dd></div>
                {outage.hours > 0 && cutoff !== null && <div><dt>Selected fold window</dt>
                  <dd>{hoursBeforeCutoff(outage.endAge + outage.hours - 1)} – {hoursBeforeCutoff(outage.endAge)} UTC</dd></div>}
                <div><dt>Scoring target</dt><dd>Original observed demand</dd></div>
              </dl>
            </>}
            <p className="secondary shock-method">Retrospective snapshot · assumed {baseline.config.availability_lag_hours}-hour publication lag.</p>
            {error && <p className="error-panel" role="alert">{error}</p>}
            <button type="button" className="button button-primary scenario-run" disabled={busy} onClick={onRun}>
              {busy ? "Running stress test…" : error ? "Retry stress test" : "Run stress test"}
            </button>
            <p className="sr-only" role="status">{busy ? "Running stress test."
              : mode === "outage" && outageResult ? `Stress result ready for ${outageLabel(outageResult.config.preset)}.`
                : mode === "outcome" && result ? `Stress result ready for ${severityLabel(result.config.severity_percent)}.` : ""}</p>
          </section>

          <div className="stress-results">
            {mode === "outage" ? <>
              {outageResult ? (
                <OutageResults result={outageResult} preset={outagePreset} model={model} modelLabel={modelLabel}
                  unit={unit} foldIndex={foldIndex} setFoldIndex={setFoldIndex} />
              ) : (
                <section className="panel empty-backtest" aria-label="Historical outage result">
                  <h2>Scenario result</h2>
                  <p className="secondary" role="status">{selectedOutage?.kind === "loaded" ? failureInfo(selectedOutage.result.execution)
                    : selectedOutage?.kind === "error" ? selectedOutage.message : busy ? "Evaluating forecasts with the selected outage…"
                      : "Choose an outage window and run the stress test to compare it with the clean result."}</p>
                </section>
              )}
              {outageEntries && <ModelComparison kind="outage" entries={outageEntries}
                label={completedOutage === undefined ? undefined : outageLabel(completedOutage)} />}
            </> : <>
              {result && fold ? (
                <>
                  <section className="panel stress-comparison" aria-labelledby="comparison-heading">
                    <div className="comparison-heading">
                      <div><h2 id="comparison-heading">Full-run comparison</h2>
                        <p className="secondary">{modelLabel} · {number(result.summary.score_count)} matched scores over {number(result.fold_count)} daily folds</p></div>
                      <p className="scenario-label">Outcome shock {severityLabel(result.config.severity_percent)}</p>
                    </div>
                    {severity !== result.config.severity_percent && <p className="secondary">Showing the last completed result.</p>}
                    <dl className="comparison-metrics">
                      <div><dt>Clean MAE ({unit})</dt><dd>{metric(result.summary.clean_mae_mw)}</dd></div>
                      <div><dt>Stressed MAE ({unit})</dt><dd>{metric(result.summary.stressed_mae_mw)}</dd></div>
                      <div><dt>Change in MAE</dt><dd><Change comparison={result.summary} unit={unit} /></dd></div>
                      <div><dt>Targets changed</dt><dd>{number(result.summary.changed_target_count)}</dd></div>
                    </dl>
                    <p className="comparison-tolerance"><span className={result.within_tolerance ? "tolerance-pass" : "tolerance-fail"}>
                      {result.within_tolerance ? "Within tolerance" : "Exceeds tolerance"}
                    </span> <span className="secondary">Illustrative rule: stressed MAE ≤ {result.config.mae_tolerance_multiplier} × clean MAE.</span></p>
                    <details className="window-comparison">
                      <summary>Leads {result.config.first_affected_lead}–{result.config.last_affected_lead} only</summary>
                      <p>{number(result.window_summary.score_count)} matched scores across all folds. Clean MAE {metric(result.window_summary.clean_mae_mw)} {unit}, stressed MAE {metric(result.window_summary.stressed_mae_mw)} {unit}. Change <Change comparison={result.window_summary} unit={unit} />.</p>
                      {diagnostics && <p>Clean signed error {signedMetric(diagnostics.affected_clean.mean_forecast_error_mw)} {unit}, stressed signed error {signedMetric(diagnostics.affected_stressed.mean_forecast_error_mw)} {unit}. Absolute error fell on {number(diagnostics.affected_improved_count)} targets and rose on {number(diagnostics.affected_worsened_count)}.</p>}
                    </details>
                  </section>

                  <FoldPicker folds={result.folds} foldIndex={foldIndex} setFoldIndex={setFoldIndex}>
                    <div><dt>Clean MAE</dt><dd>{metric(fold.comparison.clean_mae_mw)} {unit}</dd></div>
                    <div><dt>Stressed MAE</dt><dd>{metric(fold.comparison.stressed_mae_mw)} {unit}</dd></div>
                  </FoldPicker>
                  <p className="stress-chart-note">{result.config.severity_percent === 0
                    ? "Zero shock. The simulated scoring targets coincide with observed demand."
                    : `Amber marks the simulated scoring target at leads ${result.config.first_affected_lead}–${result.config.last_affected_lead}. The observations and forecast are unchanged.`}</p>
                  <ForecastChart key={`${result.run_id}:${fold.issue_at}`} fold={fold} unit={unit}
                    intervals={{ model, scenarioId: `outcome_${result.config.severity_percent}`, pointRunId: result.run_id }} />

                  <details className="panel exact-values" open>
                    <summary>Exact values <span>Fold {foldIndex + 1}</span></summary>
                    <div className="table-scroll" tabIndex={0} role="region" aria-label="Exact stress test values, scrollable">
                      <table>
                        <caption className="sr-only">Outcome shock {severityLabel(result.config.severity_percent)}, issue {timeUtc(fold.issue_at)} UTC</caption>
                        <thead><tr><th scope="col">Hour ending (UTC)</th><th scope="col">Lead</th><th scope="col">Observed demand ({unit})</th>
                          <th scope="col">Forecast ({unit})</th><th scope="col">Simulated scoring target ({unit})</th></tr></thead>
                        <tbody>{fold.points.map((point) => <tr key={point.target_at}>
                          <th scope="row">{timeUtc(point.target_at)}</th><td>{point.lead_hour}</td>
                          <td>{number(point.actual_mw)}</td><td>{number(point.forecast_mw)}</td>
                          <td className={point.target_changed ? "simulated-value" : undefined}>{number(point.simulated_target_mw)}</td>
                        </tr>)}</tbody>
                      </table>
                    </div>
                  </details>
                </>
              ) : <section className="panel empty-backtest" aria-label="Stress test result">
                <h2>Scenario result</h2>
                <p className="secondary" role="status">{selected?.kind === "loaded" ? failureInfo(selected.result.execution)
                  : selected?.kind === "error" ? selected.message : busy ? "Scoring the scenario…"
                    : "Choose a demand increase and run the stress test to compare it with the clean result."}</p>
              </section>}
              {entries && <ModelComparison kind="shock" entries={entries}
                label={completedSeverity === undefined ? undefined : `Outcome shock ${severityLabel(completedSeverity)}`} />}
            </>}
          </div>
        </div>
      )}
    </>
  );
}
