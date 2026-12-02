import { useEffect, useRef, useState } from "react";
import {
  fetchInvestigation, priorities, questions, type EvidenceSource, type Investigation,
  type InvestigationFinding, type InvestigationReport,
} from "../../api/investigator";
import { timeUtc } from "./format";

const kindLabel = {
  observed: "Observed benchmark result",
  recommendation: "Recommendation",
  explanation: "Possible explanation",
  unavailable: "Evidence unavailable",
};

function matrixUrl(source: EvidenceSource, finding: InvestigationFinding) {
  const query = new URLSearchParams({ model: source.model_id, scenario: source.scenario_id });
  if (source.run_id) query.set("run", source.run_id);
  if (source.issue_at) query.set("issue", source.issue_at);
  if (finding.id.startsWith("interval") || finding.id.startsWith("coverage") || finding.id === "recommendation" && finding.title.includes("coverage")) {
    query.set("metric", "coverage");
    if (source.interval) query.set("calibration", source.interval.calibration_run_id);
  }
  if (finding.id.startsWith("bias")) query.set("metric", "signed_error");
  if (finding.id === "largest-relative" || finding.id.startsWith("breach")) query.set("metric", "degradation");
  return `#survival?${query}`;
}

function EvidenceLinks({ finding, evidence }: { finding: InvestigationFinding; evidence: InvestigationReport["evidence"] }) {
  const links = finding.sources.flatMap((id) => {
    if (id.startsWith("search:")) {
      const [, search_id, model, severity, first, last] = id.split(":");
      const query = new URLSearchParams({ search_id, model, severity, first, last });
      return [<li key={id}><a href={`#vulnerability?${query}`}>Search cell · {severity}% · leads {first}–{last}</a></li>];
    }
    const source = evidence[id];
    if (!source) return [];
    const text = `${source.model_label} · ${source.scenario_label}${source.issue_at ? ` · ${timeUtc(source.issue_at)} UTC` : ""}`;
    return [<li key={id}><a href={matrixUrl(source, finding)}>{text}</a></li>];
  });
  if (!links.length) return null;
  const list = <ul className="investigator-links" aria-label="Source evidence">{links}</ul>;
  return links.length > 2 ? <details className="investigator-sources"><summary>Source evidence</summary>{list}</details> : list;
}

function FindingCard({ finding, evidence }: { finding: InvestigationFinding; evidence: InvestigationReport["evidence"] }) {
  return <article className="investigator-finding" data-kind={finding.kind}>
    <p className="investigator-kicker">{finding.kind === "observed" && finding.id.startsWith("vuln-") ? "Computed search finding" : kindLabel[finding.kind]}</p>
    <h3>{finding.title}</h3>
    <p>{finding.text}</p>
    <EvidenceLinks finding={finding} evidence={evidence} />
  </article>;
}

function initialSelection(): Partial<Investigation> & { search_id?: string } {
  const params = new URLSearchParams(window.location.hash.split("?")[1]);
  const model = params.get("model");
  const scenario = params.get("scenario");
  const search_id = params.get("search_id") ?? undefined;
  const question = params.get("question") as Investigation["question"] | null;
  const priority = params.get("priority") as Investigation["priority"] | null;
  if (!model || !scenario) return { question: question ?? undefined, priority: priority ?? undefined, search_id };
  return { model: model as Investigation["model"], scenario,
    question: question ?? "model_failure", priority: priority ?? "scenario", search_id };
}

export default function Investigator() {
  const [requested, setRequested] = useState<Partial<Investigation> & { search_id?: string }>(initialSelection);
  const [selection, setSelection] = useState<Investigation | null>(null);
  const [report, setReport] = useState<InvestigationReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(true);
  const answer = useRef<HTMLElement>(null);
  const submitted = useRef(false);

  useEffect(() => {
    function restoreAudit() {
      if (window.location.hash.split("?")[0] !== "#investigator") return;
      submitted.current = false;
      setError(null);
      setBusy(true);
      setRequested(initialSelection());
    }
    window.addEventListener("hashchange", restoreAudit);
    return () => window.removeEventListener("hashchange", restoreAudit);
  }, []);

  useEffect(() => {
    const request = new AbortController();
    const signal = AbortSignal.any([request.signal, AbortSignal.timeout(20_000)]);
    void fetchInvestigation(requested, signal).then((result) => {
      if (request.signal.aborted) return;
      setReport(result);
      setSelection(result.query);
    }).catch((reason: unknown) => {
      if (!request.signal.aborted) setError(reason instanceof Error ? reason.message : "The audit could not be loaded.");
    }).finally(() => {
      if (!request.signal.aborted) setBusy(false);
    });
    return () => request.abort();
  }, [requested]);

  useEffect(() => {
    if (report && !busy && !error && submitted.current) {
      const { question, priority, model, scenario, search_id } = report.query;
      const params = new URLSearchParams({ question, priority, model, scenario });
      if (search_id) params.set("search_id", search_id);
      window.history.replaceState(null, "", `#investigator?${params}`);
      answer.current?.focus();
      submitted.current = false;
    }
  }, [report, busy, error]);

  function run(next: Partial<Investigation>) {
    setError(null);
    setBusy(true);
    setRequested({ ...next });
  }

  return <>
    <header className="screen-heading"><h1 tabIndex={-1}>Statistical Investigator</h1>
      <p>Start with a finding, then follow it to the exact model, scenario or forecast fold.</p>
    </header>
    <div className="investigator-layout">
    {report && selection && <form className="panel investigator-controls" aria-label="Configure audit" onSubmit={(event) => {
      event.preventDefault();
      submitted.current = true;
      run(selection);
    }}>
      <div className="investigator-field"><label htmlFor="audit-question">Question</label>
        <select id="audit-question" value={selection.question} disabled={busy} onChange={(event) => {
          const question = event.target.value as Investigation["question"];
          const priority = question === "intervals" ? "uncertainty" : question === "model_failure" ? "scenario" : "worst_stressed_accuracy";
          setSelection({ ...selection, question, priority, search_id: question === "vulnerability" ? report.query.search_id : undefined,
            scenario: question === "outages" && !selection.scenario.startsWith("outage_") ? "outage_recent_24h" : selection.scenario });
        }}>{questions.map(({ id, label }) => <option key={id} value={id}>{label}</option>)}</select></div>
      <div className="investigator-field"><label htmlFor="audit-priority">Recommendation priority</label>
        <select id="audit-priority" value={selection.priority} disabled={busy}
          onChange={(event) => setSelection({ ...selection, priority: event.target.value as Investigation["priority"] })}>
          {priorities.map(({ id, label }) => <option key={id} value={id}>{label}</option>)}</select></div>
      <div className="investigator-field"><label htmlFor="audit-model">Model to inspect</label>
        <select id="audit-model" value={selection.model} disabled={busy}
          onChange={(event) => setSelection({ ...selection, model: event.target.value as Investigation["model"] })}>
          {report.models.map(({ id, label }) => <option key={id} value={id}>{label}</option>)}</select></div>
      <div className="investigator-field"><label htmlFor="audit-scenario">Scenario to inspect</label>
        <select id="audit-scenario" value={selection.scenario} disabled={busy}
          onChange={(event) => setSelection({ ...selection, scenario: event.target.value })}>
          {report.scenarios.map(({ id, label }) => <option key={id} value={id}>{label}</option>)}</select></div>
      <div className="investigator-actions">
        {report.provider_available && <label className="investigator-mode"><input type="checkbox" disabled={busy}
          checked={selection.mode === "provider"}
          onChange={(event) => setSelection({ ...selection, mode: event.target.checked ? "provider" : "deterministic" })} />
          Use LLM-assisted ordering</label>}
        <button className="button button-primary" type="submit" disabled={busy}>Run audit</button>
      </div>
    </form>}
    {busy && <p className="panel investigator-state" role="status">Loading statistical evidence…</p>}
    {error && <div className="panel investigator-state error-panel"><p role="alert">{error}</p>
      <button type="button" className="button" onClick={() => run(requested)}>Retry audit</button>
      {Object.keys(requested).length > 0 && <button type="button" className="button" onClick={() => run({})}>Reset audit</button>}
    </div>}
    {report && !busy && !error && <div className="investigator-results">
      <section className="panel investigator-section investigator-answer" aria-labelledby="audit-answer" tabIndex={-1} ref={answer}>
        <div className="investigator-answer-heading">
          <h2 id="audit-answer">{questions.find((question) => question.id === report.query.question)?.label}</h2>
          <span>{report.mode === "provider_assisted" ? "LLM-assisted summary" : "Deterministic summary"}</span>
        </div>
        {report.fallback && <p className="secondary" role="status">{report.fallback} Showing the deterministic summary.</p>}
        {report.answer.map((finding, index) => <div className={index === 0 ? "investigator-lead" : undefined} key={finding.id}>
          <FindingCard finding={finding} evidence={report.evidence} />
        </div>)}
      </section>
      <section className="panel investigator-section" aria-labelledby="audit-discovery">
        <h2 id="audit-discovery">Automated findings</h2>
        {report.groups.map((group) => <details key={group.id} className="investigator-group">
          <summary>{group.label}</summary>
          {group.findings.length ? group.findings.map((finding) => <FindingCard key={finding.id} finding={finding} evidence={report.evidence} />)
            : <p className="secondary">No findings in the available evidence.</p>}
        </details>)}
      </section>
      <section className="panel investigator-section" aria-labelledby="audit-assumptions">
        <h2 id="audit-assumptions">Assumptions and limits</h2>
        <ul className="investigator-assumptions">{report.assumptions.map((text) => <li key={text}>{text}</li>)}</ul>
      </section>
    </div>}
    </div>
  </>;
}
