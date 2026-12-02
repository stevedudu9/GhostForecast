import { lazy, Suspense, useEffect, useRef, useState } from "react";
import type { BaselineRun, ModelId } from "./api/baseline";
import type { OutagePreset } from "./api/historicalOutage";
import { challengerIds, fetchCleanModel, fetchOutageModel, fetchShockModel, type EvaluatedModel, type EvaluatedOutage, type EvaluatedShock, type ModelEntries } from "./api/modelComparison";
import type { ShockSeverity } from "./api/outcomeShock";
import Backtest from "./features/demo/Backtest";
import Dataset from "./features/demo/Dataset";
import { DemoGuide, Methodology } from "./features/demo/DemoGuide";
import Investigator from "./features/demo/Investigator";
import StressTest from "./features/demo/StressTest";
import SurvivalMatrix from "./features/demo/SurvivalMatrix";
import VulnerabilityPanel from "./features/demo/VulnerabilityPanel";

const views = ["dataset", "backtest", "stress", "survival", "vulnerability", "investigator", "explore"] as const;
type View = (typeof views)[number] | "custom" | "methodology";
const titles = { dataset: "Dataset", backtest: "Backtest", stress: "Stress test", survival: "Survival matrix", investigator: "Investigator", vulnerability: "Vulnerability search", custom: "Custom analysis", explore: "Scenario explorer", methodology: "Methodology" };
const shortTitles = ["Data", "Backtest", "Stress", "Matrix", "Search", "Audit", "Explore"];
const viewGroups = ["Forecast Lab", "Forecast Lab", "Stress analysis", "Stress analysis", "Stress analysis", "Evidence", "Evidence"];
const customEnabled = import.meta.env.VITE_GHOSTFORECAST_CUSTOM === true;
const savedDemo = import.meta.env.VITE_GHOSTFORECAST_DEMO_MODE === "precomputed";
const CustomAnalysis = customEnabled ? lazy(() => import("./features/custom/CustomAnalysis")) : null;
const ExplorationWorkspace = lazy(() => import("./features/custom/ExplorationWorkspace"));

type RunState =
  | { kind: "idle" | "loading" }
  | { kind: "error"; message: string }
  | { kind: "ready"; run: BaselineRun };

type StressGroup<Preset, Result> = {
  baselineRunId: string;
  preset: Preset;
  entries: ModelEntries<Result>;
};
type StressMode = "outcome" | "outage";

const coldFitTimeout = 15 * 60_000;

function activeView(): View {
  const fragment = window.location.hash.split("?")[0];
  if (customEnabled && fragment === "#custom") return "custom";
  if (fragment === "#methodology") return "methodology";
  return views.find((view) => fragment === `#${view}`) ?? "dataset";
}

function NavIcon({ view }: { view: View }) {
  return (
    <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
      {view === "dataset" ? (
        <><ellipse cx="12" cy="6" rx="8" ry="3" /><path d="M4 6v12c0 4 16 4 16 0V6M4 12c0 4 16 4 16 0" /></>
      ) : view === "stress" ? (
        <path d="M9 3h6M10 3v6l-6 9a2 2 0 0 0 2 3h12a2 2 0 0 0 2-3l-6-9V3M8 14h8" />
      ) : view === "survival" ? (
        <><rect x="3" y="4" width="18" height="16" rx="2" /><path d="M3 10h18M3 15h18M9 4v16M15 4v16" /></>
      ) : view === "investigator" ? (
        <><circle cx="10.5" cy="10.5" r="6.5" /><path d="m16 16 4 4" /></>
      ) : view === "vulnerability" ? (
        <><path d="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5" /></>
      ) : view === "explore" ? (
        <><path d="M4 7h16M4 17h16M9 4v6M15 14v6" /><circle cx="9" cy="7" r="2" /><circle cx="15" cy="17" r="2" /></>
      ) : (
        <><path d="M4 4v16h16M7 15l4-5 4 2 5-6" /><circle cx="20" cy="6" r="1.3" fill="currentColor" /></>
      )}
    </svg>
  );
}

export default function App() {
  const [view, setView] = useState(activeView);
  const [guiding, setGuiding] = useState(false);
  const [state, setState] = useState<RunState>({ kind: "idle" });
  const [foldIndex, setFoldIndex] = useState(0);
  const [model, setModel] = useState<ModelId>("seasonal_naive");
  const [cleanEntries, setCleanEntries] = useState<ModelEntries<EvaluatedModel>>({});
  const [severity, setSeverity] = useState<ShockSeverity>(0);
  const [stressMode, setStressMode] = useState<StressMode>("outcome");
  const [outagePreset, setOutagePreset] = useState<OutagePreset>("none");
  const [shockGroup, setShockGroup] = useState<StressGroup<ShockSeverity, EvaluatedShock> | null>(null);
  const [outageGroup, setOutageGroup] = useState<StressGroup<OutagePreset, EvaluatedOutage> | null>(null);
  const [shockBusy, setShockBusy] = useState(false);
  const [shockError, setShockError] = useState<string | null>(null);
  const baselineRequest = useRef<AbortController | null>(null);
  const challengerRequests = useRef(new Map<ModelId, AbortController>());
  const shockRequest = useRef<AbortController | null>(null);
  const main = useRef<HTMLElement>(null);
  const lastView = useRef(view);
  const run = state.kind === "ready" ? state.run : null;
  const error = state.kind === "error" ? state.message : null;
  const busy = state.kind === "loading";
  const challengersBusy = challengerIds.some((id) => cleanEntries[id]?.kind === "running");
  const activeShock = shockGroup?.baselineRunId === run?.run_id ? shockGroup : null;
  const activeOutage = outageGroup?.baselineRunId === run?.run_id ? outageGroup : null;
  const selectedShock = activeShock?.entries[model];
  const shockResult = selectedShock?.kind === "loaded" ? selectedShock.result.outcome : null;

  useEffect(() => {
    function onHashChange() { setView(activeView()); }
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  useEffect(() => {
    document.title = `${titles[view]} | GhostForecast`;
    if (lastView.current !== view) {
      window.scrollTo(0, 0);
      main.current?.querySelector("h1")?.focus({ preventScroll: true });
    }
    lastView.current = view;
  }, [view]);

  useEffect(() => () => {
    baselineRequest.current?.abort();
    shockRequest.current?.abort();
    challengerRequests.current.forEach((request) => request.abort());
  }, []);

  async function loadChallenger(id: ModelId, baseline: BaselineRun) {
    if (challengerRequests.current.has(id)) return;
    const request = new AbortController();
    challengerRequests.current.set(id, request);
    setCleanEntries((entries) => ({ ...entries, [id]: { kind: "running" } }));

    try {
      const signal = AbortSignal.any([request.signal, AbortSignal.timeout(coldFitTimeout)]);
      const result = await fetchCleanModel(id, signal);
      if (request.signal.aborted) return;
      if (result.execution.dataset_sha256 !== baseline.dataset.sha256) {
        throw new Error("The fixture changed. Run the baseline again from Dataset.");
      }
      setCleanEntries((entries) => ({ ...entries, [id]: { kind: "loaded", result } }));
    } catch (error) {
      if (request.signal.aborted) return;
      const message = error instanceof Error ? error.message : "The model evaluation failed.";
      setCleanEntries((entries) => ({ ...entries, [id]: { kind: "error", message } }));
    } finally {
      challengerRequests.current.delete(id);
    }
  }

  async function runBaseline(destination: "backtest" | "stress" = "backtest") {
    if (baselineRequest.current || challengerRequests.current.size || shockRequest.current) return;
    const origin = activeView();
    const request = new AbortController();
    baselineRequest.current = request;
    setState({ kind: "loading" });

    try {
      const baseline = await fetchCleanModel("seasonal_naive", AbortSignal.any([request.signal, AbortSignal.timeout(20_000)]));
      if (request.signal.aborted) return;
      const run = baseline.run;
      if (!run) throw new Error("The Seasonal Naive result could not be loaded. Retry the baseline.");
      setFoldIndex(run.folds.length - 1);
      setModel("seasonal_naive");
      setCleanEntries({ seasonal_naive: { kind: "loaded", result: baseline } });
      setState({ kind: "ready", run });
      challengerIds.forEach((id) => void loadChallenger(id, run));
      if (activeView() === origin && destination !== origin) window.location.hash = destination;
    } catch (error) {
      if (request.signal.aborted) return;
      const message = error instanceof Error ? error.message : "The baseline request failed. Retry in a moment.";
      setState({ kind: "error", message });
    } finally {
      baselineRequest.current = null;
    }
  }

  async function runStress<Preset, Result extends EvaluatedShock | EvaluatedOutage>(
    preset: Preset,
    fetchResult: (id: ModelId, preset: Preset, signal: AbortSignal) => Promise<Result>,
    setGroup: React.Dispatch<React.SetStateAction<StressGroup<Preset, Result> | null>>,
    showReferenceFailure: boolean,
  ) {
    if (!run || shockRequest.current) return;
    const request = new AbortController();
    shockRequest.current = request;
    setShockBusy(true);
    setShockError(null);

    try {
      const signal = AbortSignal.any([request.signal, AbortSignal.timeout(coldFitTimeout)]);
      const reference = await fetchResult("seasonal_naive", preset, signal);
      if (request.signal.aborted) return;
      if (reference.execution.dataset_sha256 !== run.dataset.sha256
        || (reference.outcome ? reference.outcome.baseline_run_id !== run.run_id : !showReferenceFailure)) {
        throw new Error("The clean run has changed. Run the baseline again from Dataset before comparing.");
      }
      const entries: ModelEntries<Result> = { seasonal_naive: { kind: "loaded", result: reference } };
      challengerIds.forEach((id) => { entries[id] = { kind: "running" }; });
      setGroup({ baselineRunId: run.run_id, preset, entries });
      await Promise.all(challengerIds.map(async (id) => {
        let entry: ModelEntries<Result>[ModelId];
        try {
          const result = await fetchResult(id, preset, signal);
          if (result.execution.dataset_sha256 !== run.dataset.sha256) {
            throw new Error("The fixture changed. Run the baseline again from Dataset.");
          }
          entry = { kind: "loaded", result };
        } catch (error) {
          entry = { kind: "error", message: error instanceof Error ? error.message : "The stress test failed." };
        }
        if (!request.signal.aborted) {
          setGroup((group) => group && { ...group, entries: { ...group.entries, [id]: entry } });
        }
      }));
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
          <a className="wordmark" href="#dataset"><span className="brand-mark" aria-hidden="true"><NavIcon view="backtest" /></span>Ghost<span>Forecast</span></a>
          <p>The red team for forecasts</p>
        </div>
        <nav aria-label="Main navigation" className="navigation">
          {views.map((target, index) => (
            <div className="nav-entry" key={target}>
              {viewGroups[index] !== viewGroups[index - 1] && <p className="nav-group" aria-hidden="true">{viewGroups[index]}</p>}
              <a href={`#${target}`} aria-current={view === target ? "page" : undefined}
                aria-label={target === "investigator" ? "Investigator audit" : titles[target]} data-signature={target === "vulnerability" || undefined}>
                <NavIcon view={target} />
                <span className="nav-wide">{titles[target]}</span><span className="nav-short" aria-hidden="true">{shortTitles[index]}</span>
              </a>
            </div>
          ))}
        </nav>
        <div className="sidebar-resources">
          <a href="#methodology" aria-current={view === "methodology" ? "page" : undefined}>Methodology</a>
          {customEnabled && <a href="#custom" aria-current={view === "custom" ? "page" : undefined}>Local CSV analysis</a>}
        </div>
      </aside>
      <main id="main-content" ref={main} tabIndex={-1} className="workspace-main">
        {view !== "dataset" && <div className="workspace-bar">
          <p><a href="#dataset">Forecast Lab</a><span aria-hidden="true">/</span><span>{titles[view]}</span></p>
          <span className="dataset-context">{view === "custom" ? "Local CSV workspace" : "EIA-930 · ISO New England"}</span>
        </div>}
        {guiding && <DemoGuide view={view} onExit={() => {
          setGuiding(false);
          main.current?.querySelector("h1")?.focus();
        }} />}
        {view === "dataset" ? (
          <Dataset run={run} busy={busy || challengersBusy || shockBusy} error={error} onRun={() => void runBaseline()} customEnabled={customEnabled}
            onGuide={() => {
              setGuiding(true);
              if (run) window.location.hash = "backtest";
              else void runBaseline();
            }} />
        ) : view === "methodology" ? (
          <Methodology />
        ) : view === "custom" && CustomAnalysis ? (
          <Suspense fallback={<p role="status">Opening custom analysis…</p>}><CustomAnalysis /></Suspense>
        ) : view === "explore" ? (
          <>
            <header className="screen-heading"><h1 tabIndex={-1}>Scenario explorer</h1><p>Run a what-if experiment on the saved electricity forecasts.</p></header>
            <Suspense fallback={<p role="status">Opening scenario explorer…</p>}><ExplorationWorkspace /></Suspense>
          </>
        ) : view === "stress" ? (
          <StressTest baseline={run} result={shockResult} model={model} setModel={setModel}
            baselineBusy={busy} baselineError={error} loadBaseline={() => void runBaseline("stress")}
            entries={activeShock?.entries} completedSeverity={activeShock?.preset}
            severity={severity} setSeverity={(value) => { setSeverity(value); setShockError(null); }} busy={shockBusy} error={shockError}
            mode={stressMode} setMode={(value) => { setStressMode(value); setShockError(null); }}
            outagePreset={outagePreset} setOutagePreset={(value) => { setOutagePreset(value); setShockError(null); }}
            outageEntries={activeOutage?.entries} completedOutage={activeOutage?.preset}
            onRun={() => stressMode === "outcome"
              ? void runStress(severity, fetchShockModel, setShockGroup, false)
              : void runStress(outagePreset, fetchOutageModel, setOutageGroup, true)}
            foldIndex={foldIndex} setFoldIndex={setFoldIndex} />
        ) : view === "survival" ? <SurvivalMatrix /> : view === "investigator" ? <Investigator /> : view === "vulnerability" ? (
          <VulnerabilityPanel baselineLoaded={savedDemo || run !== null} />
        ) : run ? (
          <Backtest baseline={run} entries={cleanEntries} model={model} setModel={setModel}
            retry={(id) => void loadChallenger(id, run)} foldIndex={foldIndex} setFoldIndex={setFoldIndex} />
        ) : (
          <>
            <header className="screen-heading"><h1 tabIndex={-1}>Backtest</h1></header>
            <section className="panel empty-backtest" aria-label="Backtest status">
              <p role="status">{busy ? (savedDemo ? "Loading saved baseline…" : "Running baseline…") : "Load the electricity baseline to compare forecasts with observed demand."}</p>
              {error && <p role="alert">{error}</p>}
              <button className="button button-primary" type="button" onClick={() => void runBaseline()} disabled={busy}>
                {error ? "Retry baseline" : "Load baseline"}
              </button>
            </section>
          </>
        )}
        <footer className="product-footer" aria-label="Demo resources">
          <a href="#dataset">Demo overview</a>
          <a href="#methodology">Methodology and limitations</a>
          {view !== "explore" && <a href="#explore">Scenario explorer</a>}
        </footer>
      </main>
    </div>
  );
}
