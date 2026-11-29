import { useEffect, useRef, useState } from "react";
import { fetchBaseline, type BaselineRun } from "./api/baseline";
import { fetchOutcomeShock, type OutcomeShockRun, type ShockSeverity } from "./api/outcomeShock";
import Backtest from "./features/demo/Backtest";
import Dataset from "./features/demo/Dataset";
import StressTest from "./features/demo/StressTest";

const views = ["dataset", "backtest", "stress"] as const;
type View = (typeof views)[number];
const titles = { dataset: "Dataset", backtest: "Backtest", stress: "Stress test" };

type RunState =
  | { kind: "idle" | "loading" }
  | { kind: "error"; message: string }
  | { kind: "ready"; run: BaselineRun };

function activeView(): View {
  return views.find((view) => window.location.hash === `#${view}`) ?? "dataset";
}

function NavIcon({ view }: { view: View }) {
  return (
    <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
      {view === "dataset" ? (
        <><ellipse cx="12" cy="6" rx="8" ry="3" /><path d="M4 6v12c0 4 16 4 16 0V6M4 12c0 4 16 4 16 0" /></>
      ) : view === "stress" ? (
        <path d="M9 3h6M10 3v6l-6 9a2 2 0 0 0 2 3h12a2 2 0 0 0 2-3l-6-9V3M8 14h8" />
      ) : (
        <><path d="M4 4v16h16M7 15l4-5 4 2 5-6" /><circle cx="20" cy="6" r="1.3" fill="currentColor" /></>
      )}
    </svg>
  );
}

export default function App() {
  const [view, setView] = useState(activeView);
  const [state, setState] = useState<RunState>({ kind: "idle" });
  const [foldIndex, setFoldIndex] = useState(0);
  const [severity, setSeverity] = useState<ShockSeverity>(0);
  const [shockResult, setShockResult] = useState<OutcomeShockRun | null>(null);
  const [shockBusy, setShockBusy] = useState(false);
  const [shockError, setShockError] = useState<string | null>(null);
  const baselineRequest = useRef<AbortController | null>(null);
  const shockRequest = useRef<AbortController | null>(null);
  const main = useRef<HTMLElement>(null);
  const lastView = useRef(view);
  const run = state.kind === "ready" ? state.run : null;
  const error = state.kind === "error" ? state.message : null;
  const busy = state.kind === "loading";

  useEffect(() => {
    function onHashChange() { setView(activeView()); }
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  useEffect(() => {
    document.title = `${titles[view]} | GhostForecast`;
    if (lastView.current !== view) {
      main.current?.querySelector("h1")?.focus();
    }
    lastView.current = view;
  }, [view]);

  useEffect(() => () => {
    baselineRequest.current?.abort();
    shockRequest.current?.abort();
  }, []);

  async function runBaseline() {
    if (baselineRequest.current) return;
    const request = new AbortController();
    baselineRequest.current = request;
    setState({ kind: "loading" });

    try {
      const run = await fetchBaseline(AbortSignal.any([request.signal, AbortSignal.timeout(20_000)]));
      if (request.signal.aborted) return;
      setFoldIndex(run.folds.length - 1);
      setState({ kind: "ready", run });
      if (window.location.hash !== "#backtest") window.location.hash = "backtest";
    } catch (error) {
      if (request.signal.aborted) return;
      const message = error instanceof Error ? error.message : "The baseline request failed. Retry in a moment.";
      setState({ kind: "error", message });
    } finally {
      baselineRequest.current = null;
    }
  }

  async function runShock() {
    if (!run || shockRequest.current) return;
    const request = new AbortController();
    shockRequest.current = request;
    setShockBusy(true);
    setShockError(null);

    try {
      const signal = AbortSignal.any([request.signal, AbortSignal.timeout(20_000)]);
      const result = await fetchOutcomeShock(severity, signal);
      if (request.signal.aborted) return;
      if (result.baseline_run_id !== run.run_id) {
        throw new Error("The clean run has changed. Run the baseline again from Dataset before comparing.");
      }
      setShockResult(result);
    } catch (error) {
      if (request.signal.aborted) return;
      setShockError(error instanceof Error ? error.message : "The stress test failed. Retry in a moment.");
    } finally {
      shockRequest.current = null;
      if (!request.signal.aborted) setShockBusy(false);
    }
  }

  return (
    <div className="workspace">
      <a className="skip-link" href="#main-content" onClick={(event) => {
        event.preventDefault();
        main.current?.focus();
      }}>Skip to main content</a>
      <aside className="sidebar">
        <div className="brand">
          <a className="wordmark" href="#dataset">Ghost<span>Forecast</span></a>
          <p>Electricity forecasting lab</p>
        </div>
        <nav aria-label="Main navigation" className="navigation">
          {views.map((target) => (
            <a key={target} href={`#${target}`} aria-current={view === target ? "page" : undefined}>
              <NavIcon view={target} />
              {titles[target]}
            </a>
          ))}
        </nav>
      </aside>
      <main id="main-content" ref={main} tabIndex={-1} className="workspace-main">
        {view === "dataset" ? (
          <Dataset run={run} busy={busy} error={error} onRun={() => void runBaseline()} />
        ) : view === "stress" ? (
          <StressTest baseline={run} result={shockResult?.baseline_run_id === run?.run_id ? shockResult : null}
            severity={severity} setSeverity={(value) => { setSeverity(value); setShockError(null); }} busy={shockBusy} error={shockError}
            onRun={() => void runShock()} foldIndex={foldIndex} setFoldIndex={setFoldIndex} />
        ) : run ? (
          <Backtest run={run} foldIndex={foldIndex} setFoldIndex={setFoldIndex} />
        ) : (
          <>
            <header className="screen-heading"><h1 tabIndex={-1}>Backtest</h1></header>
            <section className="panel empty-backtest" aria-label="Backtest status">
              <p role="status">{busy ? "Running baseline…" : "Run the electricity baseline to inspect the forecast and its accuracy."}</p>
              {error && <p role="alert">{error}</p>}
              <a className="button button-primary" href="#dataset">Go to Dataset</a>
            </section>
          </>
        )}
      </main>
    </div>
  );
}
