import { useEffect, useRef, useState, type ChangeEvent } from "react";
import { customLimit, discardJob, getJob, listColumns, startJob, type Config, type CustomResult, type Job } from "../../api/custom";
import CustomResults from "./CustomResults";
import ExplorationWorkspace from "./ExplorationWorkspace";
import "./custom.css";

const defaultConfig: Config = { timestamp_column: "", target_column: "", unit: "", season: 24, horizon: 12, step: 24,
  calibration_folds: 10, evaluation_folds: 4 };
const settings = [
  { key: "season", label: "Seasonal period (hours)", min: 2, max: 168 },
  { key: "horizon", label: "Forecast horizon (hours)", min: 1, max: 24 },
  { key: "step", label: "Origin spacing (hours)", min: 1, max: 48 },
  { key: "calibration_folds", label: "Calibration folds", min: 9, max: 12 },
  { key: "evaluation_folds", label: "Final evaluation folds", min: 2, max: 8 },
] as const;

export default function CustomAnalysis() {
  const [columns, setColumns] = useState<string[]>([]);
  const [source, setSource] = useState<string | null>(null);
  const [config, setConfig] = useState(defaultConfig);
  const [token, setToken] = useState<string | null>(null);
  const [job, setJob] = useState<Job | null>(null);
  const [result, setResult] = useState<CustomResult | null>(null);
  const [reference, setReference] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [stopping, setStopping] = useState(false);
  const [retry, setRetry] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const currentToken = useRef<string | null>(null);
  const cleanToken = useRef<string | null>(null);
  const request = useRef<AbortController | null>(null);
  const mounted = useRef(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const pageHeading = useRef<HTMLHeadingElement>(null);
  const resultsHeading = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    mounted.current = true;
    pageHeading.current?.focus();
    return () => {
      mounted.current = false;
      request.current?.abort();
      if (currentToken.current) void discardJob(currentToken.current).catch(() => {});
      if (cleanToken.current) void discardJob(cleanToken.current).catch(() => {});
    };
  }, []);

  useEffect(() => {
    if (!token) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    const activeToken = token;

    async function poll() {
      try {
        const loaded = await getJob(activeToken, AbortSignal.any([controller.signal, AbortSignal.timeout(5000)]));
        if (controller.signal.aborted) return;
        setJob(loaded);
        if (loaded.status === "running" || loaded.status === "cancelling") {
          timer = setTimeout(() => void poll(), 350);
        } else {
          const clean = loaded.status === "ready" && "analysis_id" in loaded.result ? loaded.result : null;
          if (clean) {
            cleanToken.current = activeToken;
            setReference(activeToken);
            setResult(clean);
          } else void discardJob(activeToken).catch(() => {});
          setToken(null);
          setStopping(false);
          currentToken.current = null;
        }
      } catch (reason) {
        if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : "The analysis status is unavailable.");
      }
    }

    void poll();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [token, retry]);

  useEffect(() => { if (result) resultsHeading.current?.focus(); }, [result]);

  function discardReference() {
    if (cleanToken.current) void discardJob(cleanToken.current).catch(() => {});
    cleanToken.current = null;
    setReference(null);
    setResult(null);
  }

  async function openFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    request.current?.abort();
    setColumns([]);
    setSource(null);
    setJob(null);
    discardReference();
    setError(null);
    setUploading(false);
    if (!file) return;
    if (file.size > customLimit) {
      setError("The CSV exceeds 384 KiB. Trim the file and try again.");
      return;
    }
    const controller = new AbortController();
    request.current = controller;
    setUploading(true);
    try {
      let csv: string;
      try {
        csv = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(await file.arrayBuffer());
      } catch {
        throw new Error("The file must be readable UTF-8 CSV text.");
      }
      const payload = await listColumns(csv, AbortSignal.any([controller.signal, AbortSignal.timeout(5000)]));
      if (controller.signal.aborted) return;
      setColumns(payload.columns);
      setSource(csv);
      setConfig((current) => ({ ...current, timestamp_column: payload.columns[0], target_column: payload.columns[1] }));
    } catch (reason) {
      if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : "The CSV could not be opened.");
    } finally {
      if (!controller.signal.aborted) setUploading(false);
    }
  }

  async function run() {
    if (source === null || busy || token) return;
    const controller = new AbortController();
    request.current = controller;
    setBusy(true);
    setJob(null);
    discardReference();
    setError(null);
    try {
      // Let an in-flight admission finish so a token can still be discarded when the view has closed.
      const accepted = await startJob(source, config, AbortSignal.timeout(8000));
      if (!mounted.current || controller.signal.aborted) {
        void discardJob(accepted.token).catch(() => {});
        return;
      }
      currentToken.current = accepted.token;
      setToken(accepted.token);
    } catch (reason) {
      if (mounted.current) setError(reason instanceof Error ? reason.message : "The analysis could not start.");
    } finally {
      if (mounted.current) setBusy(false);
    }
  }

  async function cancel() {
    if (!token) return;
    setStopping(true);
    setError(null);
    try {
      const stopped = await discardJob(token);
      if (stopped.status === "discarded") {
        setResult(null);
        setJob({ status: "cancelled", message: "Analysis discarded." });
        setToken(null);
        currentToken.current = null;
        setStopping(false);
      } else {
        setRetry((current) => current + 1);
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to cancel. The worker has a time limit.");
      setStopping(false);
    }
  }

  function clear() {
    request.current?.abort();
    setUploading(false);
    discardReference();
    setSource(null);
    setColumns([]);
    setJob(null);
    setError(null);
    if (fileInput.current) fileInput.current.value = "";
  }

  const running = busy || token !== null;
  return <>
    <header className="screen-heading"><h1 tabIndex={-1} ref={pageHeading}>Custom analysis</h1>
      <p>Run a live backtest and stress audit on one uploaded hourly series.</p>
    </header>
    <p className="custom-back"><a href="#dataset">Return to electricity demo</a></p>
    <form className="panel custom-panel custom-form" aria-label="Configure custom analysis" onSubmit={(event) => { event.preventDefault(); void run(); }}>
      <div className="custom-wide custom-field">
        <label htmlFor="custom-file">Hourly CSV</label>
        <input id="custom-file" type="file" accept=".csv,text/csv" ref={fileInput} disabled={running} onChange={(event) => void openFile(event)} aria-describedby="custom-file-hint" />
        <p id="custom-file-hint" className="secondary">UTF-8 CSV, up to 384 KiB and 4,096 rows. Use continuous hourly timestamps with an explicit UTC offset or Z.</p>
        <p className="secondary">The service processes uploads in memory. Keep this tab open to receive your results.</p>
      </div>
      {columns.length > 0 && <>
        {([ ["timestamp_column", "Timestamp column"], ["target_column", "Numerical target column"] ] as const).map(([key, label]) => (
          <div className="custom-field" key={key}><label htmlFor={`custom-${key}`}>{label}</label>
            <select id={`custom-${key}`} value={config[key]} disabled={running} onChange={(event) => setConfig({ ...config, [key]: event.target.value })}>
              {columns.map((column) => <option key={column}>{column}</option>)}
            </select></div>
        ))}
        <div className="custom-field"><label htmlFor="custom-unit">Target unit</label>
          <input id="custom-unit" required maxLength={24} placeholder="e.g. kW, °C, or units" value={config.unit} disabled={running}
            onChange={(event) => setConfig({ ...config, unit: event.target.value })} /></div>
        {settings.map(({ key, label, min, max }) => <div className="custom-field" key={key}>
          <label htmlFor={`custom-${key}`}>{label}</label>
          <input id={`custom-${key}`} type="number" required min={min} max={max} step={1} disabled={running}
            value={Number.isNaN(config[key]) ? "" : config[key]} onChange={(event) => setConfig({ ...config, [key]: event.target.valueAsNumber })} />
        </div>)}
        <p className="custom-wide secondary">Calibration uses earlier folds. Every fit uses an assumed one-hour publication lag. The seasonal period sets Seasonal Naive and the seasonal-reference preset.</p>
      </>}
      <div className="custom-wide custom-actions">
        <button type="submit" className="button button-primary" disabled={source === null || uploading || running}>Run custom analysis</button>
        {running ? <button type="button" className="button" disabled={!token || stopping} onClick={() => void cancel()}>{stopping ? "Stopping…" : "Cancel analysis"}</button>
          : (source || result || error) && <button type="button" className="button" onClick={clear}>Clear dataset</button>}
      </div>
    </form>
    {(running || uploading) && <div className="panel custom-panel custom-state">
      <p role="status">{uploading ? "Reading CSV columns…" : stopping ? "Stopping worker…" : job && "stage" in job ? `${job.stage}…` : "Starting analysis worker…"}</p>
      {job?.status === "running" && job.total > 0 && <progress aria-label="Forecast fits completed" value={job.completed} max={job.total} />}
    </div>}
    {error && <div className="panel custom-panel error-panel custom-state"><p role="alert">{error}</p>
      {token && <button type="button" className="button" onClick={() => { setError(null); setRetry((current) => current + 1); }}>Retry status</button>}
    </div>}
    {job && "message" in job && <p className={`panel custom-panel custom-state ${job.status === "cancelled" ? "" : "error-panel"}`}
      role={job.status === "cancelled" ? "status" : "alert"}>{job.message}</p>}
    {result && <CustomResults result={result} heading={resultsHeading} />}
    {result && reference && <ExplorationWorkspace key={reference} reference={reference} csv={source}
      unit={result.config.unit} horizon={result.config.horizon} />}
  </>;
}
