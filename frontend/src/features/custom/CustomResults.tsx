import { useEffect, useRef, useState, type RefObject } from "react";
import type { Cell, CustomResult, Scenario } from "../../api/custom";
import type { ExplorationReport } from "../../api/exploration";
import { duration } from "../demo/ModelComparison";
import { metric, number, signedMetric, timeUtc } from "../demo/format";

const metrics = {
  mae: "Absolute MAE",
  degradation: "Relative MAE change",
  signed: "Signed error",
  coverage: "Empirical coverage",
  winkler: "Mean Winkler score",
} as const;
type Metric = keyof typeof metrics;
const families = { clean: "Reference", outcome_shock: "Simulated outcome shock", historical_outage: "Historical input outage" };
const exact = new Intl.NumberFormat("en", { maximumSignificantDigits: 12 });
type EvidenceReport = Pick<ExplorationReport, "unit" | "scenarios" | "cells" | "calibration" | "models" | "nominal_percent" | "tolerance_percent" | "audit">;

function valueFor(cell: Cell, name: Metric): number | null {
  if (cell.status === "unavailable") return null;
  switch (name) {
    case "mae": return cell.mae;
    case "degradation": return cell.degradation_percent;
    case "signed": return cell.signed_error;
    case "coverage": return cell.interval?.coverage_percent ?? null;
    case "winkler": return cell.interval?.mean_winkler ?? null;
  }
}

function cellValue(value: number | null, name: Metric, unit: string) {
  if (value === null) return "Unavailable";
  if (name === "coverage") return `${metric(value)}%`;
  if (name === "degradation") return `${signedMetric(value)}%`;
  return `${name === "signed" ? signedMetric(value) : metric(value)} ${unit}`;
}

function CellEvidence({ cell, scenario, result, onClose, heading, id }: {
  cell: Cell; scenario: Scenario; result: EvidenceReport; onClose: () => void; heading: RefObject<HTMLHeadingElement | null>; id: string;
}) {
  const [selectedFold, setSelectedFold] = useState(0);
  const unit = result.unit;
  const calibration = result.calibration[cell.model];
  const label = result.models[cell.model];
  const fold = cell.status === "ready" ? cell.folds[selectedFold] : null;

  return <section className="panel custom-panel" aria-labelledby={`${id}-evidence-heading`}>
    <div className="custom-row"><div><h3 tabIndex={-1} id={`${id}-evidence-heading`} ref={heading}>{label} evidence</h3>
      <p className="secondary">{families[scenario.family]} · {scenario.label}</p></div>
      <button type="button" className="button" onClick={onClose}>Close evidence</button>
    </div>
    {cell.status === "unavailable" ? <div role="status">
      <p>{cell.reason}</p>
      {cell.failed_issue_at && <p>Stopped at {timeUtc(cell.failed_issue_at)} UTC after {number(cell.score_count)} scores.</p>}
    </div> : <>
      <dl className="custom-facts">
        <div><dt>Clean MAE</dt><dd>{metric(cell.clean_mae)} {unit}</dd></div>
        <div><dt>Selected MAE</dt><dd>{metric(cell.mae)} {unit}</dd></div>
        <div><dt>Signed error</dt><dd>{signedMetric(cell.signed_error)} {unit}</dd></div>
        <div><dt>Recorded evaluation</dt><dd>{cell.evaluation_ms === null ? "Unavailable" : scenario.family === "outcome_shock"
          ? "Reuses clean forecasts" : duration(cell.evaluation_ms)}</dd></div>
      </dl>
      {cell.interval ? <p>Nominal {result.nominal_percent}% per lead. Coverage {metric(cell.interval.coverage_percent)}%
        {` (${cell.interval.covered_count} of ${cell.interval.score_count}) · shortfall ${metric(cell.interval.coverage_deficit_pp)} pp · mean width ${metric(cell.interval.mean_width)} ${unit} · mean Winkler ${metric(cell.interval.mean_winkler)} ${unit}.`}
        {` Calibration used ${calibration.residual_count} earlier residuals${calibration.rank !== null ? ` with rank ${calibration.rank} per lead` : ""}.`}</p>
        : <p role="status">Prediction intervals unavailable.{calibration.failed_issue_at && ` Calibration stopped at ${timeUtc(calibration.failed_issue_at)} UTC.`}</p>}
      {scenario.family === "outcome_shock" && <p className="secondary">The scoring target changes on affected leads. The clean forecast and bounds are reused.</p>}
      {scenario.family === "historical_outage" && <p className="secondary">The forecast uses simulated missing inputs with forward fill from the previous observation. Scoring uses the original targets.</p>}
      {cell.affected_count !== undefined && <p>{number(cell.affected_count)} {scenario.family === "historical_outage" ? "masked input rows across folds" : "changed scoring targets"}.</p>}
      <div className="custom-field custom-fold"><label htmlFor={`${id}-fold`}>Fold issue (UTC)</label>
        <select id={`${id}-fold`} value={selectedFold} onChange={(event) => setSelectedFold(Number(event.target.value))}>
          {cell.folds.map((item, index) => <option key={item.issue_at} value={index}>{timeUtc(item.issue_at)} UTC</option>)}
        </select></div>
      {fold && <><p className="secondary">Cutoff {timeUtc(fold.cutoff_at)} UTC · Fold MAE {metric(fold.mae)} {unit}</p>
        <div className="table-scroll" role="region" tabIndex={0} aria-label="Scrollable custom fold evidence">
          <table><caption className="sr-only">Exact scored values by lead</caption><thead><tr>
            <th scope="col">Target (UTC)</th><th scope="col">Lead</th><th scope="col">Observed ({unit})</th>
            {scenario.family === "outcome_shock" && <th scope="col">Simulated target ({unit})</th>}
            <th scope="col">Forecast ({unit})</th>
            {cell.interval && <><th scope="col">Lower ({unit})</th><th scope="col">Upper ({unit})</th><th scope="col">Covered</th></>}
          </tr></thead><tbody>{fold.points.map((point) => <tr key={point.lead}>
            <th scope="row">{timeUtc(point.target_at)}</th><td>{point.lead}</td><td>{exact.format(point.observed)}</td>
            {scenario.family === "outcome_shock" && <td>{exact.format(point.scoring_target)}</td>}
            <td>{exact.format(point.forecast)}</td>
            {point.lower !== null && point.upper !== null && <><td>{exact.format(point.lower)}</td><td>{exact.format(point.upper)}</td><td>{point.covered ? "Yes" : "No"}</td></>}
          </tr>)}</tbody></table>
        </div></>}
    </>}
  </section>;
}

export default function CustomResults({ result, heading }: { result: CustomResult; heading: RefObject<HTMLHeadingElement | null> }) {
  const expected = result.config.horizon * result.config.evaluation_folds;
  return <div className="custom-results">
    <section className="panel custom-panel" aria-labelledby="custom-result-heading">
      <h2 tabIndex={-1} ref={heading} id="custom-result-heading">Custom analysis results</h2>
      <p>{number(result.rows)} hourly rows · {result.config.unit} · {result.protocol}</p>
      <p className="secondary">Calibration issues {timeUtc(result.calibration_issues[0])} – {timeUtc(result.calibration_issues.at(-1)!)} UTC.
        {` Last calibration target ${timeUtc(result.last_calibration_target_at)} UTC.`}</p>
      <p className="secondary">Final issues {timeUtc(result.final_issues[0])} – {timeUtc(result.final_issues.at(-1)!)} UTC.
        {` A complete cell scores ${expected} forecasts.`}</p>
      <details><summary>Upload fingerprint</summary><code>{result.dataset_sha256}</code></details>
    </section>
    <EvidenceMatrix result={{ ...result, unit: result.config.unit }} />
  </div>;
}

export function EvidenceMatrix({ result, exploratory = false }: { result: EvidenceReport; exploratory?: boolean }) {
  const [display, setDisplay] = useState<Metric>("mae");
  const [selected, setSelected] = useState<Cell | null>(null);
  const evidence = useRef<HTMLHeadingElement>(null);
  const trigger = useRef<HTMLButtonElement | null>(null);
  const unit = result.unit;
  const id = exploratory ? "exploratory" : "custom";
  const selectedScenario = result.scenarios.find(({ id }) => selected?.scenario === id);
  const byId = new Map<string, Cell>(result.cells.map((cell) => [`${cell.model}:${cell.scenario}`, cell]));
  const values = result.cells.flatMap((cell) => {
    const raw = valueFor(cell, display);
    return raw === null ? [] : [display === "coverage" ? Math.abs(result.nominal_percent - raw) : display === "signed" ? Math.abs(raw) : raw];
  });
  const min = Math.min(...values), max = Math.max(...values);

  useEffect(() => { if (selected) evidence.current?.focus(); }, [selected]);

  function inspect(cell: Cell, button: HTMLButtonElement) {
    trigger.current = button;
    if (selected === cell) evidence.current?.focus();
    else setSelected(cell);
  }

  return <>
    <section className="panel custom-panel" aria-labelledby={`${id}-matrix-heading`}>
      <div className="custom-row"><div><h2 id={`${id}-matrix-heading`}>{exploratory ? "Exploratory" : "Custom"} Survival Matrix</h2>
        <p className="secondary">{result.tolerance_percent}% deterioration tolerance against each model’s clean MAE.</p></div>
        <div className="custom-field"><label htmlFor={`${id}-metric`}>Display metric</label>
          <select id={`${id}-metric`} value={display} onChange={(event) => setDisplay(event.target.value as Metric)}>
            {Object.entries(metrics).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select></div></div>
      <div className="table-scroll" tabIndex={0} role="region" aria-label={`Scrollable ${id} survival matrix`}>
        <table className="custom-matrix"><thead><tr><th scope="col">Model</th>
          {result.scenarios.map((scenario) => <th scope="col" key={scenario.id}>{scenario.label}<small>{families[scenario.family]}</small></th>)}
        </tr></thead><tbody>{Object.entries(result.models).map(([model, label]) => <tr key={model}>
          <th scope="row">{label}</th>{result.scenarios.map((scenario) => {
            const cell = byId.get(`${model}:${scenario.id}`)!;
            const raw = valueFor(cell, display);
            const score = raw === null ? null : display === "coverage" ? Math.abs(result.nominal_percent - raw) : display === "signed" ? Math.abs(raw) : raw;
            const heat = score === null ? undefined : max > min ? Math.min(4, Math.floor(5 * (score - min) / (max - min))) : 0;
            const caption = cell.status === "unavailable" ? cell.reason : cell.within_tolerance === null ? `${cell.score_count} scores`
              : cell.within_tolerance ? "Within tolerance" : "Exceeds tolerance";
            return <td key={scenario.id}><button type="button" className="matrix-cell" data-heat={heat}
              aria-label={`${label}, ${scenario.label}, ${cellValue(raw, display, unit)}. ${caption} Inspect evidence`}
              aria-expanded={selected === cell} onClick={(event) => inspect(cell, event.currentTarget)}>
              <strong>{cellValue(raw, display, unit)}</strong><span className="matrix-cell-status"
                data-tolerance={cell.status === "ready" ? cell.within_tolerance ?? undefined : undefined}>{caption}</span>
            </button></td>;
          })}</tr>)}</tbody></table>
      </div>
    </section>
    {selected && selectedScenario && <CellEvidence key={`${selected.model}:${selected.scenario}`} cell={selected} result={result}
      scenario={selectedScenario} heading={evidence} id={id} onClose={() => { setSelected(null); trigger.current?.focus(); }} />}
    <section className="panel custom-panel custom-audit" aria-labelledby={`${id}-audit-heading`}>
      <h2 id={`${id}-audit-heading`}>{exploratory ? "Exploratory Statistical Investigator" : "Deterministic Investigator"}</h2>
      {[{ id: "summary", label: "Key findings", findings: result.audit.answer }, ...result.audit.groups].map((group) => (
        <details key={group.id} open={group.id === "summary" || undefined}><summary>{group.label}</summary>
          {group.findings.length === 0 && <p className="secondary">No findings in the available evidence.</p>}
          {group.findings.map((item) => <article key={item.id}>
            <h3>{item.title}</h3><p>{item.text}</p>
            <div className="custom-actions">{item.sources.map((id) => {
              const cell = byId.get(id);
              const detail = result.scenarios.find((scenario) => scenario.id === cell?.scenario);
              return cell && detail && <button className="button" key={id} type="button"
                onClick={(event) => inspect(cell, event.currentTarget)}>{result.models[cell.model]} · {detail.label}</button>;
            })}</div>
          </article>)}
        </details>
      ))}
      <ul>{result.audit.assumptions.map((text) => <li key={text}>{text}</li>)}</ul>
    </section>
  </>;
}
