import type { ModelId } from "../../api/baseline";
import { modelChoices, type EvaluatedModel, type EvaluatedOutage, type EvaluatedShock, type ModelEntries, type ModelExecution } from "../../api/modelComparison";
import { metric, number, signedMetric, timeUtc } from "./format";

type ComparisonProps =
  | { kind: "clean"; entries: ModelEntries<EvaluatedModel>; retry: (model: ModelId) => void }
  | { kind: "shock"; entries: ModelEntries<EvaluatedShock>; label?: string }
  | { kind: "outage"; entries: ModelEntries<EvaluatedOutage>; label?: string };

export function ModelPicker({ model, onChange }: { model: ModelId; onChange: (model: ModelId) => void }) {
  return (
    <div className="model-picker">
      <label htmlFor="model-select">Model</label>
      <select id="model-select" value={model} onChange={(event) => onChange(event.target.value as ModelId)}>
        {modelChoices.map((choice) => <option key={choice.id} value={choice.id}>{choice.label}</option>)}
      </select>
    </div>
  );
}

export function duration(ms: number) {
  return ms < 1000 ? `${metric(ms)} ms` : `${metric(ms / 1000)} s`;
}

export function failureInfo(execution?: ModelExecution) {
  if (!execution?.failed_issue_at) return execution?.failure_reason ?? "This model has no complete result.";
  const reason = execution.failure_reason === "The forecast fit failed." ? "" : (execution.failure_reason ?? "");
  return [`Fit failed at ${timeUtc(execution.failed_issue_at)} UTC.`, reason,
    `${number(execution.score_count)} of ${number(execution.expected_score_count)} scores completed.`].filter(Boolean).join(" ");
}

export default function ModelComparison(props: ComparisonProps) {
  const scenario = props.kind !== "clean";
  const outage = props.kind === "outage";
  return (
    <section className="panel model-comparison" aria-labelledby="model-comparison-heading">
      <h2 id="model-comparison-heading">{scenario ? "Scenario comparison" : "Model comparison"}</h2>
      {props.kind !== "clean" && props.label && <p className="comparison-preset">{props.label}</p>}
      <p className="secondary">{outage ? "Each model uses the same historical outage. Both forecasts are scored against observed demand."
        : scenario ? "All models use the same outcome targets. Scoring reuses the clean forecasts." : "All models use the same UTC origins, cutoffs, and targets."}</p>
      <p className="secondary">Signed error is forecast minus scoring target.</p>
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Model comparison values, scrollable">
        <table>
          <thead><tr><th scope="col">Model</th><th scope="col">Clean MAE (MW)</th>
            {scenario && <><th scope="col">{outage ? "Outage" : "Stressed"} MAE (MW)</th><th scope="col">Change</th></>}
            <th scope="col">{outage ? "Outage signed error (MW)" : scenario ? "Stressed signed error (MW)" : "Signed error (MW)"}</th>
            <th scope="col">{outage ? "Outage evaluation" : "Clean evaluation"}</th>
            {scenario && <th scope="col">{outage ? "Outage scoring" : "Shock scoring"}</th>}
            <th scope="col">Scores</th><th scope="col" className="model-status">Status</th></tr></thead>
          <tbody>{modelChoices.map(({ id, label }) => {
            const clean = props.kind === "clean" ? props.entries[id] : undefined;
            const shock = props.kind === "shock" ? props.entries[id] : undefined;
            const historical = props.kind === "outage" ? props.entries[id] : undefined;
            const entry = clean ?? shock ?? historical;
            const execution = entry?.kind === "loaded" ? entry.result.execution : undefined;
            const comparison = shock ?? historical;
            const outcome = comparison?.kind === "loaded" ? comparison.result.outcome : null;
            const scoring = comparison?.kind === "loaded" ? comparison.result.scoring_ms : null;
            const cleanMae = clean?.kind === "loaded" ? clean.result.run?.summary.mae_mw : outcome?.summary.clean_mae_mw;
            const signedError = clean?.kind === "loaded" ? clean.result.signed_errors?.mean_forecast_error_mw
              : shock?.kind === "loaded" ? shock.result.diagnostics?.stressed.mean_forecast_error_mw
                : historical?.kind === "loaded" ? historical.result.outcome?.corrupted_signed_errors.mean_forecast_error_mw : undefined;
            const fitFailed = execution?.status === "unavailable";
            const requestFailed = entry?.kind === "error";
            const unavailable = fitFailed || requestFailed;
            return (
              <tr key={id} data-model={id}>
                <th scope="row">{label}</th>
                <td>{cleanMae !== undefined ? metric(cleanMae) : "—"}</td>
                {scenario && <><td>{outcome ? metric(outcome.summary.stressed_mae_mw) : "—"}</td>
                  <td>{outcome && outcome.summary.degradation_percent !== null ? `${signedMetric(outcome.summary.degradation_percent)}%` : "—"}</td></>}
                <td>{signedError !== undefined ? signedMetric(signedError) : "—"}</td>
                <td>{execution ? duration(execution.evaluation_ms) : "—"}</td>
                {scenario && <td>{scoring !== null ? duration(scoring) : "—"}</td>}
                <td>{execution ? `${number(execution.score_count)} / ${number(execution.expected_score_count)}` : "—"}</td>
                <td className="model-status">
                  {unavailable ? <><strong>Unavailable</strong>
                    <span>{requestFailed ? entry.message : failureInfo(execution)}</span>
                    {props.kind === "clean" && id !== "seasonal_naive" && <button className="button" type="button" onClick={() => props.retry(id)}>Retry {label}</button>}</>
                    : execution ? outcome ? outcome.within_tolerance ? "Within tolerance" : "Exceeds tolerance" : "Complete"
                      : entry?.kind === "running" ? "Running…" : "Not run"}
                  {execution && execution.warnings.length > 0 && <details>
                    <summary>Fit warnings ({execution.warnings.length})</summary>
                    <ul>{execution.warnings.map((warning) => <li key={warning}>{warning}</li>)}</ul>
                  </details>}
                </td>
              </tr>
            );
          })}</tbody>
        </table>
      </div>
    </section>
  );
}
