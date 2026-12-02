import { useEffect, useState } from "react";
import { fetchSurvivalMatrix, type SurvivalMatrixRun } from "../../api/survival";
import { metric } from "./format";
import "./product.css";

export const demoSteps = [
  { id: "dataset", label: "Dataset", instruction: "Start with the pinned New England hourly demand series." },
  { id: "backtest", label: "Backtest", instruction: "Compare the five models, then pick a daily fold to inspect its forecasts and observed demand." },
  { id: "stress", label: "Stress test", instruction: "Choose Outcome shock and +25%, then run the test. Compare clean and stressed MAE." },
  { id: "survival", label: "Survival matrix", instruction: "Switch to empirical coverage and open a cell to inspect its forecasts and scored targets." },
  { id: "investigator", label: "Investigator", instruction: "Ask which model is most reliable, then follow a source link to check the evidence." },
  { id: "explore", label: "Scenario explorer", instruction: "Try an example instruction, inspect its structured preview, then confirm the run." },
] as const;

export function DemoGuide({ view, onExit }: { view: string; onExit: () => void }) {
  const index = demoSteps.findIndex((step) => step.id === view);
  const step = demoSteps[index];
  if (!step) return null;
  const next = demoSteps[index + 1];
  return <section className="guided-step" aria-label="Guided demo">
    <div><p className="step-position">Guided demo · {index + 1} of {demoSteps.length}</p>
      <p>{step.instruction}</p></div>
    <div className="product-actions">
      {next && <a className="button" href={`#${next.id}`}>Next: {next.label}</a>}
      <button className="button guide-exit" type="button" onClick={onExit}>{next ? "Exit guide" : "Finish guide"}</button>
    </div>
  </section>;
}

function evidence(model: string, scenario: string, selected = "mae") {
  return `#survival?model=${model}&scenario=${scenario}&metric=${selected}`;
}

export function BenchFindings() {
  const [data, setData] = useState<SurvivalMatrixRun | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    void fetchSurvivalMatrix(AbortSignal.any([abort.signal, AbortSignal.timeout(15_000)]))
      .then((result) => { if (!abort.signal.aborted) { setData(result); setStatus("ready"); } })
      .catch(() => { if (!abort.signal.aborted) setStatus("error"); });
    return () => abort.abort();
  }, [attempt]);
  const findings: { title: string; text: string; href: string; link: string;
    comparison?: { clean: number; outage: number; model: string } }[] = [];
  if (data) {
    const cleanLeader = data.rows.find((row) => row.model_id === data.leaders.clean?.mae[0]);
    const clean = cleanLeader?.cells.find((cell) => cell.scenario_id === "clean")?.scores;
    const outage = cleanLeader?.cells.find((cell) => cell.scenario_id === "outage_recent_6h")?.scores;
    const coverage = cleanLeader && data.uncertainty[cleanLeader.model_id]?.outage_recent_6h?.metrics?.coverage_percent;
    const cleanCoverage = cleanLeader && data.uncertainty[cleanLeader.model_id]?.clean?.metrics?.coverage_percent;
    if (cleanLeader && clean && outage && outage.mae_mw > clean.mae_mw && coverage != null && cleanCoverage != null && coverage < cleanCoverage) {
      findings.push({ title: "Clean accuracy can hide outage risk",
        text: `${cleanLeader.label} led the clean backtest. During the six-hour input outage, its interval coverage fell to ${metric(coverage)}%.`,
        comparison: { model: cleanLeader.label, clean: clean.mae_mw, outage: outage.mae_mw },
        href: evidence(cleanLeader.model_id, "outage_recent_6h", "coverage"), link: "Inspect six-hour outage" });
    }
    const ets = data.rows.find((row) => row.model_id === "auto_ets")?.cells.find((cell) => cell.scenario_id === "outcome_25")?.scores;
    const shockLeader = data.rows.find((row) => row.model_id === data.leaders.outcome_25?.mae[0]);
    const shock = shockLeader?.cells.find((cell) => cell.scenario_id === "outcome_25")?.scores;
    if (ets?.degradation_percent != null && ets.degradation_percent < 0 && shockLeader && shock && ets.mae_mw > shock.mae_mw) {
      findings.push({ title: "Relative improvement can mask higher error",
        text: `Under the +25% outcome shock, AutoETS improved by ${metric(Math.abs(ets.degradation_percent))}%, yet its ${metric(ets.mae_mw)} MW MAE was higher than ${shockLeader.label}’s ${metric(shock.mae_mw)} MW.`,
        href: evidence("auto_ets", "outcome_25"), link: "Inspect outcome shock" });
    }
    const ranked = data.rows.filter((row) => row.robustness.worst_mae_mw != null)
      .sort((a, b) => a.robustness.worst_mae_mw! - b.robustness.worst_mae_mw!);
    const robust = ranked.length === data.rows.length ? ranked[0] : undefined;
    const worst = robust?.cells.find((cell) => !data.scenarios.find((scenario) => scenario.id === cell.scenario_id)?.is_control
      && cell.scores?.mae_mw === robust.robustness.worst_mae_mw);
    if (robust?.robustness.worst_mae_mw != null && worst) {
      findings.push({ title: "Worst-case accuracy changes the choice",
        text: `${robust.label} had the lowest worst-case MAE, ${metric(robust.robustness.worst_mae_mw)} MW, across the ${robust.robustness.ready_count} nonzero presets.`,
        href: evidence(robust.model_id, worst.scenario_id), link: "Inspect worst-case evidence" });
    }
  }
  return <section className="benchmark-highlights" aria-labelledby="findings-heading">
    <h2 id="findings-heading" className="ledger-title">What the electricity benchmark found</h2>
    {status === "loading" && <p className="secondary" role="status">Loading verified findings…</p>}
    {status === "error" && <div className="product-actions"><p role="status">The findings are temporarily unavailable.</p>
      <button className="button" type="button" onClick={() => { setStatus("loading"); setAttempt(attempt + 1); }}>Retry findings</button></div>}
    {status === "ready" && (findings.length ? <ul className="finding-list">{findings.map(({ title, text, href, link, comparison }) =>
      <li key={title} className={comparison ? "lead-finding" : undefined}>
        <h3>{title}</h3>
        {comparison && <div className="evidence-comparison" aria-label={`${comparison.model} mean absolute error in MW`}>
          <p className="secondary">{comparison.model} MAE <span>MW</span></p>
          {[{ label: "Clean", value: comparison.clean }, { label: "Six-hour outage", value: comparison.outage }].map(({ label, value }) =>
            <div key={label} className="evidence-bar-row">
              <span>{label}</span><strong>{metric(value)}</strong>
              <meter aria-hidden="true" min={0} max={comparison.outage} value={value} />
            </div>)}
        </div>}
        <p>{text}</p><a href={href}>{link}</a>
      </li>)}</ul>
      : <p className="secondary">Prepare the complete demo benchmark to see its verified findings.</p>)}
  </section>;
}

export function Methodology() {
  return <>
    <header className="screen-heading"><h1 tabIndex={-1}>Methodology and limitations</h1>
      <p>How to read accuracy, uncertainty, and stress results.</p></header>
    <section className="panel methods-panel" aria-labelledby="metric-guide-heading">
      <h2 id="metric-guide-heading">Metric guide</h2>
      <dl className="metric-guide">
        <div><dt>Mean absolute error (MAE)</dt><dd>The average size of a forecast miss in the original units. Lower is better.</dd></div>
        <div><dt>MAE degradation</dt><dd>The percentage change from the same model’s clean MAE. Positive values mean larger errors. The demo flags increases above 25%. Compare absolute MAE as well.</dd></div>
        <div><dt>Empirical coverage</dt><dd>The percentage of scoring targets inside their predicted intervals. Compare it with the 90% target and read it alongside interval width.</dd></div>
        <div><dt>Winkler score</dt><dd>Interval width plus a penalty for a missed target that grows with the distance outside the interval. Lower is better at the same nominal coverage and in the same units.</dd></div>
      </dl>
    </section>
    <section className="panel methods-panel" aria-labelledby="protocol-heading">
      <h2 id="protocol-heading">How the demo evaluates forecasts</h2>
      <ul>
        <li>Five models score the same 28 daily origins and 24-hour horizons. Each run sees only data available by its cutoff. Weekly Seasonal Naive is the reference.</li>
        <li>Chronos-Bolt Small uses a fixed Amazon checkpoint. Its pretraining overlap with the EIA series is unknown. The public demo serves saved forecasts.</li>
        <li>Interval calibration uses earlier out-of-sample forecast errors. The final evaluation never supplies calibration targets.</li>
        <li>Outcome shocks change simulated scoring targets. Historical outages mask earlier inputs and regenerate forecasts against the original scoring targets.</li>
      </ul>
      <h2>Limitations</h2>
      <ul>
        <li>The EIA series is a retrospective snapshot. Its one-hour publication lag is an assumption and the source may contain revisions.</li>
        <li>The stress scenarios are controlled sensitivity tests. They supply neither event probabilities nor causal predictions.</li>
        <li>Time dependence and distribution shifts can weaken conformal coverage guarantees. Rankings apply to these origins, models and scenarios.</li>
      </ul>
    </section>
  </>;
}
