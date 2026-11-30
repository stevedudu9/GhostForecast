import { useEffect, useRef, useState } from "react";
import {
  fetchSurvivalMatrix, isIntervalMetric, matrixMetrics, matrixValue, scenarioFamilies,
  type MatrixCell, type MatrixMetric, type MatrixRow, type MatrixScenario, type SurvivalMatrixRun,
} from "../../api/survival";
import { intervalReliabilityNote } from "../../api/intervals";
import MatrixEvidence from "./MatrixEvidence";
import { duration } from "./ModelComparison";
import { metric, number, signedMetric } from "./format";

function metricText(value: number | null, selected: MatrixMetric) {
  if (value === null) return "—";
  if (selected === "mae" || selected === "winkler") return metric(value);
  if (selected === "coverage") return `${metric(value)}%`;
  return `${signedMetric(value)}${selected === "degradation" ? "%" : ""}`;
}

function cellStatus(cell: MatrixCell) {
  if (!cell.scores) return cell.status === "not_run" ? "Not run" : "Unavailable";
  if (cell.scores.within_tolerance === null) return "Reference";
  return cell.scores.within_tolerance ? "Within tolerance" : "Exceeds tolerance";
}

function magnitude(value: number, selected: MatrixMetric, nominal: number) {
  if (selected === "coverage") return Math.abs(value - nominal);
  return selected === "signed_error" ? Math.abs(value) : value;
}

function modelHeading(row: MatrixRow) {
  return row.model_id === "seasonal_naive" ? `${row.label} (weekly)` : row.label;
}

function matrixFragment() {
  return window.location.hash.startsWith("#survival?") ? window.location.hash.split("?")[1] : "";
}

const summaryColumns: {
  label: string;
  read: (row: MatrixRow) => number | null;
  format: (value: number) => string;
}[] = [
  { label: "Clean MAE (MW)", read: (row) => row.cells[0].scores?.mae_mw ?? null, format: metric },
  { label: "Mean stressed MAE (MW)", read: (row) => row.robustness.mean_mae_mw, format: metric },
  { label: "Worst stressed MAE (MW)", read: (row) => row.robustness.worst_mae_mw, format: metric },
  { label: "Mean degradation", read: (row) => row.robustness.mean_degradation_percent, format: (value) => metricText(value, "degradation") },
  { label: "Worst degradation", read: (row) => row.robustness.worst_degradation_percent, format: (value) => metricText(value, "degradation") },
  { label: "Clean evaluation", read: (row) => row.cells[0].scores ? row.cells[0].evaluation_ms : null, format: duration },
  { label: "All outage refits", read: (row) => row.robustness.outage_evaluation_ms, format: duration },
];

function Tradeoffs({ data }: { data: SurvivalMatrixRun }) {
  const total = data.scenarios.filter((scenario) => !scenario.is_control).length;
  const best = summaryColumns.map(({ read }) =>
    Math.min(...data.rows.map(read).filter((value): value is number => value !== null)));

  const example = data.scenarios.flatMap((scenario, index) => {
    if (scenario.is_control) return [];
    const leaders = data.leaders[scenario.id];
    const relative = data.rows.find((row) => row.model_id === leaders.degradation[0]);
    const absolute = data.rows.find((row) => row.model_id === leaders.mae[0]);
    const relativeScores = relative?.cells[index].scores;
    const absoluteScores = absolute?.cells[index].scores;
    if (!relative || !absolute || !relativeScores || !absoluteScores || relativeScores.degradation_percent === null
      || relativeScores.degradation_percent >= 0 || relativeScores.mae_mw <= absoluteScores.mae_mw) return [];
    return [{ scenario, relative, absolute, relativeScores, absoluteScores }];
  })[0];

  return (
    <section className="panel matrix-tradeoffs" aria-labelledby="matrix-summary-heading">
      <h2 id="matrix-summary-heading">Accuracy, robustness and runtime</h2>
      <p className="secondary">Means and worst cases cover the {total} nonzero presets. The mean gives each tested preset one value. The presets have no estimated real-world probabilities.</p>
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Model robustness summaries, scrollable">
        <table>
          <thead><tr><th scope="col">Model</th>
            {summaryColumns.slice(0, 5).map((column) => <th key={column.label} scope="col">{column.label}</th>)}
            <th scope="col">Exceeds tolerance</th>
            {summaryColumns.slice(5).map((column) => <th key={column.label} scope="col">{column.label}</th>)}
          </tr></thead>
          <tbody>{data.rows.map((row) => {
            const summary = row.robustness;
            const cells = summaryColumns.map(({ label, read, format }, index) => {
              const value = read(row);
              const wins = value !== null && best[index] === value;
              return <td key={label} className={wins ? "matrix-summary-best" : undefined}>
                {value === null ? "—" : format(value)}{wins && <span className="matrix-best">Best</span>}
              </td>;
            });
            return <tr key={row.model_id} data-summary-model={row.model_id}><th scope="row">{modelHeading(row)}</th>
              {cells.slice(0, 5)}
              <td>{summary.ready_count ? `${summary.exceeds_count} / ${summary.ready_count}` : "—"}
                {summary.ready_count !== total && <small>{summary.ready_count} of {total} ready</small>}</td>
              {cells.slice(5)}
            </tr>;
          })}</tbody>
        </table>
      </div>
      <p className="secondary">Missing results leave full-set summaries blank. Outage time sums recorded evaluation times for the nonzero outage presets. Outcome shocks reuse clean forecasts.</p>
      <p className="matrix-interpretation">Relative change starts from each model’s own clean error. A model can improve under a preset and still miss demand by more MW than a different model.</p>
      {example && <p className="secondary matrix-example">Under {scenarioFamilies[example.scenario.family].toLowerCase()} ({example.scenario.label}),
        {" "}{example.relative.label} improves by {metric(Math.abs(example.relativeScores.degradation_percent ?? 0))}% and records {metric(example.relativeScores.mae_mw)} {data.dataset.unit} MAE.
        {" "}{example.absolute.label} has {metric(example.absoluteScores.mae_mw)} {data.dataset.unit} MAE under the same preset.</p>}
    </section>
  );
}

export default function SurvivalMatrix() {
  const [data, setData] = useState<SurvivalMatrixRun | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const [selectedMetric, setSelectedMetric] = useState<MatrixMetric>("mae");
  const [mobileScenario, setMobileScenario] = useState<string | null>(null);
  const [selection, setSelection] = useState<{ row: MatrixRow; cell: MatrixCell; scenario: MatrixScenario; issue?: string } | null>(null);
  const [fragment, setFragment] = useState(matrixFragment);
  const [linkError, setLinkError] = useState<string | null>(null);
  const trigger = useRef<HTMLButtonElement | null>(null);
  const scenarioSelect = useRef<HTMLSelectElement>(null);

  useEffect(() => {
    const request = new AbortController();
    const signal = AbortSignal.any([request.signal, AbortSignal.timeout(20_000)]);
    void fetchSurvivalMatrix(signal).then((matrix) => {
      if (!request.signal.aborted) setData(matrix);
    }).catch((reason: unknown) => {
      if (!request.signal.aborted) setError(reason instanceof Error ? reason.message : "Unable to load the survival matrix.");
    }).finally(() => {
      if (!request.signal.aborted) setLoading(false);
    });
    return () => request.abort();
  }, [attempt]);

  useEffect(() => {
    const sync = () => setFragment(matrixFragment());
    window.addEventListener("hashchange", sync);
    return () => window.removeEventListener("hashchange", sync);
  }, []);

  useEffect(() => {
    if (!data || !fragment) return;
    const params = new URLSearchParams(fragment);
    const scenario = data.scenarios.find(({ id }) => id === params.get("scenario"));
    const row = data.rows.find(({ model_id }) => model_id === params.get("model"));
    const cell = row?.cells.find(({ scenario_id }) => scenario_id === scenario?.id);
    const expectedRun = params.get("run");
    const calibration = params.get("calibration");
    const requestedMetric = matrixMetrics.find(({ id }) => id === params.get("metric"));
    if (!row || !scenario || !cell || (expectedRun && cell.run_id !== expectedRun)
      || (calibration && data.uncertainty[row.model_id]?.[scenario.id]?.calibration_run_id !== calibration)) {
      setSelection(null);
      setLinkError("This link does not match the saved evidence. Choose a current matrix cell to inspect it.");
      return;
    }
    setLinkError(null);
    setSelectedMetric(requestedMetric?.id ?? "mae");
    setMobileScenario(scenario.id);
    setSelection({ row, cell, scenario, issue: params.get("issue") ?? undefined });
  }, [data, fragment]);

  useEffect(() => {
    if (selection) document.getElementById("matrix-evidence-heading")?.focus();
  }, [selection]);

  function reload() {
    setError(null);
    setLoading(true);
    setSelection(null);
    setAttempt(attempt + 1);
  }

  function closeEvidence() {
    setSelection(null);
    clearLink();
    const button = trigger.current;
    if (button?.getClientRects().length) button.focus();
    else scenarioSelect.current?.focus();
  }

  function clearLink() {
    if (matrixFragment()) window.history.replaceState(null, "", "#survival");
    setFragment("");
    setLinkError(null);
  }

  const intervalMode = isIntervalMetric(selectedMetric);
  const nominal = data?.nominal_interval_percent ?? 0;
  const readyValues = data?.rows.flatMap((row) => row.cells.flatMap((cell) => {
    const value = matrixValue(cell.scores, selectedMetric, data.uncertainty[row.model_id]?.[cell.scenario_id]);
    return value === null ? [] : [magnitude(value, selectedMetric, nominal)];
  })) ?? [];
  const low = Math.min(...readyValues);
  const high = Math.max(...readyValues);
  const metricChoice = matrixMetrics.find((option) => option.id === selectedMetric) ?? matrixMetrics[0];
  const visibleScenario = mobileScenario ?? data?.scenarios.find((scenario) => !scenario.is_control)?.id ?? "clean";
  const bestIntervalValues = intervalMode ? data?.scenarios.map((scenario, index) =>
    Math.min(...data.rows.flatMap((row) => {
      const value = matrixValue(row.cells[index].scores, selectedMetric, data.uncertainty[row.model_id]?.[scenario.id]);
      return value === null ? [] : [magnitude(value, selectedMetric, nominal)];
    }))) : undefined;

  return (
    <>
      <header className="screen-heading matrix-heading">
        <div><h1 tabIndex={-1}>Forecast survival matrix</h1><p>Compare forecast accuracy across the same controlled disruptions.</p></div>
        <button className="button" type="button" onClick={reload} disabled={loading}>{error ? "Retry matrix" : "Refresh results"}</button>
      </header>
      {error && <p className="panel error-panel matrix-load-status" role="alert">{error}{data ? " Showing the last loaded results." : ""}</p>}
      {linkError && <p className="panel error-panel matrix-load-status" role="alert">{linkError}</p>}
      {loading && <p className="panel matrix-load-status" role="status">Loading saved benchmark results…</p>}
      {data && <>
        <section className="panel survival-grid" aria-labelledby="survival-grid-heading">
          <div className="matrix-toolbar">
            <div><h2 id="survival-grid-heading">Model by scenario</h2>
              <p className="secondary">{number(data.fold_count)} UTC folds · {number(data.horizon_hours)} leads per fold · {number(data.expected_score_count)} scores per complete cell</p></div>
            <div className="matrix-select">
              <label htmlFor="matrix-metric">Display metric</label>
              <select id="matrix-metric" value={selectedMetric} onChange={(event) => setSelectedMetric(event.target.value as MatrixMetric)}>
                {matrixMetrics.map((option) => <option key={option.id} value={option.id}>{option.label}</option>)}
              </select>
            </div>
          </div>
          <p className="matrix-rule"><strong>{number((data.mae_tolerance_multiplier - 1) * 100)}% deterioration tolerance</strong>
            <span className="secondary">Stressed MAE ≤ {data.mae_tolerance_multiplier} × clean MAE</span></p>
          {intervalMode && <p className="secondary matrix-scope">Nominal {number(nominal)}% per lead. {intervalReliabilityNote}</p>}
          <div className="matrix-select matrix-scenario-select">
            <label htmlFor="matrix-scenario">Scenario</label>
            <select ref={scenarioSelect} id="matrix-scenario" value={visibleScenario}
              onChange={(event) => { clearLink(); setMobileScenario(event.target.value); setSelection(null); }}>
              {Object.entries(scenarioFamilies).map(([family, label]) => (
                <optgroup key={family} label={label}>{data.scenarios.filter((scenario) => scenario.family === family).map((scenario) =>
                  <option key={scenario.id} value={scenario.id}>{scenario.label}</option>)}</optgroup>
              ))}
            </select>
          </div>
          <div className="matrix-grid-scroll table-scroll" tabIndex={0} role="region" aria-label="Model-by-scenario heatmap, scrollable">
            <table className="matrix-grid">
              <caption className="sr-only">{metricChoice.label} by model and scenario</caption>
              <thead>
                <tr className="matrix-groups"><td aria-hidden="true" />
                  {Object.entries(scenarioFamilies).map(([family, label]) => <th key={family} scope="colgroup" data-family={family}
                    colSpan={data.scenarios.filter((scenario) => scenario.family === family).length}>{label}</th>)}
                </tr>
                <tr><th scope="col">Model</th>{data.scenarios.map((scenario) => (
                  <th scope="col" key={scenario.id} className={scenario.id === visibleScenario ? "" : "matrix-off-mobile"}>
                    <span className="matrix-mobile-family">{scenarioFamilies[scenario.family]} · </span>{scenario.label}</th>
                ))}</tr>
              </thead>
              <tbody>{data.rows.map((row) => <tr key={row.model_id} data-matrix-model={row.model_id}>
                <th scope="row">{modelHeading(row)}</th>
                {data.scenarios.map((scenario, index) => {
                  const cell = row.cells[index];
                  const uncertainty = data.uncertainty[row.model_id]?.[scenario.id];
                  const value = matrixValue(cell.scores, selectedMetric, uncertainty);
                  const text = metricText(value, selectedMetric);
                  const best = intervalMode
                    ? value !== null && bestIntervalValues?.[index] === magnitude(value, selectedMetric, nominal)
                    : data.leaders[scenario.id][selectedMetric].includes(row.model_id);
                  const status = intervalMode
                    ? uncertainty?.metrics ? "Intervals scored" : uncertainty?.status === "unavailable" ? "Unavailable" : "Not prepared"
                    : cellStatus(cell);
                  const level = value === null ? undefined : high > low
                    ? Math.min(4, Math.floor(5 * (magnitude(value, selectedMetric, nominal) - low) / (high - low))) : 0;
                  const selected = selection?.row.model_id === row.model_id && selection?.scenario.id === scenario.id;
                  return <td key={scenario.id} className={scenario.id === visibleScenario ? "" : "matrix-off-mobile"}>
                    <button type="button" className="matrix-cell" aria-expanded={selected} data-scenario={scenario.id} data-heat={level}
                      aria-controls={selected ? "matrix-evidence" : undefined}
                      aria-label={`${modelHeading(row)}, ${scenarioFamilies[scenario.family]} ${scenario.label}, ${metricChoice.label} ${value === null ? "unavailable" : text + (selectedMetric === "degradation" || selectedMetric === "coverage" ? "" : ` ${data.dataset.unit}`)}, ${status}.${best ? " Best available." : ""} Inspect evidence`}
                      onClick={(event) => {
                        clearLink();
                        trigger.current = event.currentTarget;
                        setMobileScenario(scenario.id);
                        setSelection({ row, cell, scenario });
                      }}>
                      <span className="matrix-value">{text}{best && <span className="matrix-best">Best</span>}</span>
                      {!intervalMode && cell.scores && scenario.family !== "clean" && <span className="matrix-delta">
                        {selectedMetric === "mae"
                          ? `${signedMetric(cell.scores.mae_change_mw)} MW${cell.scores.degradation_percent === null ? "" : ` · ${metricText(cell.scores.degradation_percent, "degradation")}`}`
                          : `MAE ${metric(cell.scores.mae_mw)} MW`}</span>}
                      {!intervalMode && cell.scores && scenario.family !== "clean" && <span className="matrix-mobile-clean">Clean MAE {metric(cell.scores.clean_mae_mw)} MW</span>}
                      {intervalMode && uncertainty?.metrics && <span className="matrix-delta">
                        {selectedMetric === "coverage" ? `Shortfall ${metric(uncertainty.metrics.coverage_deficit_pp)} pp`
                          : `Width ${metric(uncertainty.metrics.mean_width_mw)} ${data.dataset.unit}`}</span>}
                      <span className="matrix-cell-status" data-tolerance={intervalMode ? undefined : (cell.scores?.within_tolerance ?? undefined)}>{status}</span>
                      <span className="matrix-count">{intervalMode
                        ? uncertainty?.metrics ? `${number(uncertainty.metrics.covered_count)} / ${number(uncertainty.metrics.score_count)} covered` : "No interval scores"
                        : `${number(cell.score_count)}${cell.status === "ready" ? "" : ` / ${number(data.expected_score_count)}`} scores`}</span>
                    </button>
                  </td>;
                })}
              </tr>)}</tbody>
            </table>
          </div>
          <p className="matrix-key secondary"><span className="matrix-swatches" aria-hidden="true"><i /><i /><i /><i /><i /></span>
            <span>{metricChoice.description} Best marks the leading available value in each scenario.
              {selectedMetric === "coverage" ? "" : ` ${metricChoice.label} ${selectedMetric === "degradation" ? "uses percent" : `uses ${data.dataset.unit}`}.`}</span></p>
          <p className="secondary matrix-scope">Outcome shocks change the scoring target. Historical outages change the inputs used to make the forecast.
            {" "}Retrospective snapshot with an assumed {data.availability_lag_hours}-hour publication lag.</p>
          {!data.rows.some((row) => row.cells[0].status === "ready") && <p className="matrix-scope">
            Prepare results from <a href="#dataset">Dataset</a> or use the local benchmark command.</p>}
        </section>
        {selection && <MatrixEvidence key={`${selection.row.model_id}:${selection.scenario.id}:${selection.issue ?? ""}`}
          model={selection.row.model_id} label={modelHeading(selection.row)} scenario={selection.scenario} issue={selection.issue}
          initial={selection.cell} expected={data.expected_score_count} unit={data.dataset.unit} onClose={closeEvidence} />}
        <Tradeoffs data={data} />
      </>}
    </>
  );
}
