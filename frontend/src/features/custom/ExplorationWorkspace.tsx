import { useEffect, useRef, useState } from "react";
import { discardJob, getJob } from "../../api/custom";
import { requestExploration, type ExplorationReport, type Preview, type StructuredScenario } from "../../api/exploration";
import { EvidenceMatrix } from "./CustomResults";
import "./custom.css";

function ScenarioDetails({ scenario }: { scenario: StructuredScenario }) {
  if (scenario.kind === "historical_outage") {
    return <dl className="custom-facts">
      <div><dt>Type</dt><dd>Historical input outage</dd></div>
      <div><dt>Window</dt><dd>Cutoff ages {scenario.newest_age_hours}–{scenario.newest_age_hours + scenario.duration_hours - 1} hours, inclusive</dd></div>
      <div><dt>Duration</dt><dd>{scenario.duration_hours} hours per fold</dd></div>
      <div><dt>Execution</dt><dd>Forward-fill from earlier history and refit. Observed scoring targets stay fixed.</dd></div>
    </dl>;
  }
  return <dl className="custom-facts">
    <div><dt>Type</dt><dd>{scenario.kind === "additive" ? "Additive outcome shock" : "Multiplicative outcome shock"}</dd></div>
    <div><dt>Severity</dt><dd>{scenario.severity > 0 ? "+" : ""}{scenario.severity} {scenario.unit}</dd></div>
    <div><dt>Window</dt><dd>Leads {scenario.first_lead}–{scenario.last_lead}, inclusive in each fold</dd></div>
    <div><dt>Execution</dt><dd>Rescore saved forecasts and unchanged interval bounds against simulated targets.</dd></div>
  </dl>;
}

export default function ExplorationWorkspace({ reference, csv, unit = "MW", horizon = 24 }: {
  reference?: string; csv?: string | null; unit?: string; horizon?: number;
}) {
  const [instruction, setInstruction] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [report, setReport] = useState<ExplorationReport | null>(null);
  const [pending, setPending] = useState(false);
  const [token, setToken] = useState<string | null>(null);
  const [progress, setProgress] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [retry, setRetry] = useState(0);
  const [cancelling, setCancelling] = useState(false);
  const liveToken = useRef<string | null>(null);
  const mounted = useRef(false);
  const previewHeading = useRef<HTMLHeadingElement>(null);
  const reportHeading = useRef<HTMLHeadingElement>(null);
  const id = reference ? "custom-scenario" : "demo-scenario";

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      if (liveToken.current) void discardJob(liveToken.current).catch(() => {});
    };
  }, []);

  useEffect(() => {
    if (!token) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    const activeToken = token;

    async function poll() {
      try {
        const job = await getJob(activeToken, AbortSignal.any([controller.signal, AbortSignal.timeout(10_000)]));
        if (controller.signal.aborted) return;
        if (job.status === "running" || job.status === "cancelling") {
          setProgress(job.status === "running" && job.total > 1 ? `${job.stage} · ${job.completed}/${job.total}` : job.stage);
          timer = setTimeout(() => void poll(), 400);
        } else {
          setToken(null);
          liveToken.current = null;
          setCancelling(false);
          setProgress(job.status === "cancelled" ? "Scenario cancelled." : null);
          if (job.status === "ready" && "scenario" in job.result) setReport(job.result);
          else if (job.status === "failed" || job.status === "timed_out") setError(job.message);
          void discardJob(activeToken).catch(() => {});
        }
      } catch (reason) {
        if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : "Scenario status is unavailable.");
      }
    }
    void poll();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [token, retry]);

  useEffect(() => { if (preview) previewHeading.current?.focus(); }, [preview]);
  useEffect(() => { if (report) reportHeading.current?.focus(); }, [report]);

  async function compile() {
    setPreview(null);
    setError(null);
    setProgress(null);
    setPending(true);
    try {
      const result = await requestExploration<Preview>("preview", { instruction, mode: "offline" }, reference);
      if (mounted.current) setPreview(result);
    } catch (reason) {
      if (mounted.current) setError(reason instanceof Error ? reason.message : "Please clarify the scenario.");
    } finally {
      if (mounted.current) setPending(false);
    }
  }

  async function execute() {
    if (!preview || pending || token) return;
    setPending(true);
    setError(null);
    setProgress(null);
    setReport(null);
    const data = { scenario: preview.scenario, confirmation: preview.confirmation };
    try {
      if (reference) {
        const accepted = await requestExploration<{ token: string }>("run", {
          ...data, csv: preview.scenario.kind === "historical_outage" ? csv : null,
        }, reference);
        if (mounted.current) {
          liveToken.current = accepted.token;
          setToken(accepted.token);
          setProgress("Starting scenario worker");
        } else void discardJob(accepted.token).catch(() => {});
      } else {
        const result = await requestExploration<ExplorationReport>("run", data);
        if (mounted.current) setReport(result);
      }
    } catch (reason) {
      if (mounted.current) setError(reason instanceof Error ? reason.message : "The scenario could not run.");
    } finally {
      if (mounted.current) setPending(false);
    }
  }

  async function cancel() {
    if (!token) return;
    setCancelling(true);
    setError(null);
    try {
      const result = await discardJob(token);
      if (result.status === "discarded") {
        liveToken.current = null;
        setToken(null);
        setCancelling(false);
        setProgress("Scenario discarded.");
      } else setRetry((current) => current + 1);
    } catch (reason) {
      setCancelling(false);
      setError(reason instanceof Error ? reason.message : "Unable to cancel the scenario.");
    }
  }

  const busy = pending || token !== null;
  const examples = [
    `Increase targets by 15% on leads ${Math.min(7, horizon)}–${Math.min(12, horizon)}`,
    `Add 2 ${unit} on leads ${Math.min(2, horizon)}–${Math.min(5, horizon)}`,
    ...(reference ? ["Mask the last 6 hours of inputs"] : []),
  ];
  return <div className="custom-results">
    <section className="panel custom-panel scenario-composer" aria-labelledby={`${id}-title`}>
      <h2 id={`${id}-title`}>Build an exploratory stress scenario</h2>
      <p className="secondary">Write an instruction and review the parsed scenario. Results stay separate from the frozen benchmark.</p>
      <form className="scenario-form" onSubmit={(event) => { event.preventDefault(); void compile(); }}>
        <div className="custom-field">
          <label htmlFor={id}>Scenario instruction</label>
          <textarea id={id} rows={3} maxLength={240} required value={instruction} disabled={busy}
            placeholder="Increase targets by 15% on leads 7–12" aria-describedby={`${id}-hint`}
            onChange={(event) => { setInstruction(event.target.value); setPreview(null); setError(null); }} />
          <p className="secondary" id={`${id}-hint`}>Give the severity, units and inclusive window within leads 1–{horizon}.
            {reference && " For an outage, give the window relative to each cutoff."}</p>
        </div>
        <div className="custom-actions" aria-label="Example instructions">
          {examples.map((example) =>
            <button type="button" className="button scenario-example" key={example} disabled={busy}
              onClick={() => { setInstruction(example); setPreview(null); setError(null); }}>{example}</button>)}
        </div>
        {!reference && <p className="secondary">Saved electricity forecasts support outcome shocks. Historical outages require a live CSV analysis.</p>}
        <button className="button button-primary" type="submit" disabled={busy || !instruction.trim()}>Preview scenario</button>
      </form>
    </section>
    {error && <div className="panel custom-panel error-panel"><p role="alert">{error}</p>
      {token && <button type="button" className="button" onClick={() => { setError(null); setRetry((current) => current + 1); }}>Retry status</button>}
    </div>}
    {preview && <section className="panel custom-panel scenario-preview" aria-labelledby={`${id}-preview`}>
      <h2 ref={previewHeading} tabIndex={-1} id={`${id}-preview`}>Structured scenario preview</h2>
      <p className="secondary">Review the offline interpretation before running the scenario.</p>
      <ScenarioDetails scenario={preview.scenario} />
      <div className="custom-actions"><button className="button button-primary" type="button" disabled={busy} onClick={() => void execute()}>Confirm and run scenario</button>
        {token && <button className="button" type="button" disabled={cancelling} onClick={() => void cancel()}>{cancelling ? "Stopping…" : "Cancel scenario"}</button>}</div>
    </section>}
    {(pending || progress) && <p className="panel custom-panel" role="status">{progress ?? "Processing scenario request…"}</p>}
    {report && <div className="custom-results" key={JSON.stringify(report.scenario)}>
      <h2 ref={reportHeading} tabIndex={-1}>Exploratory scenario results</h2>
      <EvidenceMatrix result={report} exploratory />
    </div>}
  </div>;
}
