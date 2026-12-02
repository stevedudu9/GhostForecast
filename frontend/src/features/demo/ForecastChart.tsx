import { useEffect, useRef, useState } from "react";
import type { Fold } from "../../api/baseline";
import type { OutageFold } from "../../api/historicalOutage";
import type { IntervalContext } from "../../api/intervals";
import type { ShockFold } from "../../api/outcomeShock";
import { IntervalExactValues, IntervalStatus, useChartIntervals } from "./ChartIntervals";
import { number, timeUtc } from "./format";

const observedColor = "#E5ECF4";
const forecastColor = "#8AD4EC";
const simulatedColor = "#FFC265";
const outageColor = "#B8B8F7";
const outageLabel = "Forecast from corrupted inputs";
const visibleBands = new Set<string>();

type Plotly = typeof import("plotly.js-basic-dist-min")["default"];

export default function ForecastChart({ fold, unit, intervals }: {
  fold: Fold | ShockFold | OutageFold;
  unit: string;
  intervals?: IntervalContext;
}) {
  const plotElement = useRef<HTMLDivElement>(null);
  const plotlyRef = useRef<Plotly | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [visible, setVisible] = useState([true, true, true]);
  const traceVisibility = useRef(visible);
  const [attempt, setAttempt] = useState(0);
  const [showBand, setShowBand] = useState(() => visibleBands.has(intervals?.pointRunId ?? ""));
  const uncertainty = useChartIntervals(intervals);
  const intervalFold = uncertainty.data?.folds.find((item) => item.issue_at === fold.issue_at);
  const band = showBand ? intervalFold : undefined;
  const lastTarget = fold.points[fold.points.length - 1].target_at;
  const hasOutage = "history" in fold && fold.history.length > 0;
  const hasShock = "comparison" in fold && !("history" in fold) && fold.comparison.changed_target_count > 0;
  const forecastLabel = "history" in fold ? "Clean forecast" : "Forecast";

  useEffect(() => {
    const element = plotElement.current;
    if (!element) return;
    let active = true;
    let plotly: Plotly | undefined;
    let removeViewportListener: (() => void) | undefined;

    async function drawChart(node: HTMLDivElement) {
      try {
        const { default: library } = await import("plotly.js-basic-dist-min");
        if (!active) return;
        plotly = library;
        const x = fold.points.map((point) => point.target_at);
        const hover = (name: string) => `${name}: %{y:,.0f} ${unit}<extra></extra>`;
        const common = { x, type: "scatter", mode: "lines+markers", connectgaps: false };
        const viewport = window.matchMedia("(max-width: 767px)");
        const compact = viewport.matches;
        const issueLabel = `Issue ${timeUtc(fold.issue_at)} UTC`;

        const traces: object[] = [
          { ...common, name: "Observed demand", y: fold.points.map((point) => point.actual_mw),
            line: { color: observedColor, width: 2.25 }, marker: { size: 4 }, hovertemplate: hover("Observed") },
          { ...common, name: forecastLabel, y: fold.points.map((point) => point.forecast_mw),
            line: { color: forecastColor, dash: "dash", width: 2.25 }, marker: { size: 4, symbol: "square" }, hovertemplate: hover(forecastLabel) },
        ];
        const shapes: object[] = [{ type: "line", xref: "x", yref: "paper", x0: fold.issue_at, x1: fold.issue_at,
          y0: 0, y1: 1, line: { color: "#AAB6C4", width: 1, dash: "dot" } }];

        if ("comparison" in fold && !("history" in fold) && hasShock) {
          const changed = fold.points.filter((point) => point.target_changed);
          traces.push({ ...common, name: "Simulated scoring target",
            y: fold.points.map((point) => point.target_changed ? point.simulated_target_mw : null),
            line: { color: simulatedColor, width: 2.25, dash: "dot" }, marker: { size: 6, symbol: "diamond" },
            hovertemplate: `Simulated target: %{y:,.1f} ${unit}<extra></extra>` });
          shapes.push({ type: "rect", xref: "x", yref: "paper", y0: 0, y1: 1, layer: "below",
            x0: changed[0].target_at, x1: changed[changed.length - 1].target_at,
            fillcolor: "rgba(255,194,101,0.12)", line: { width: 0 } });
        }
        if ("history" in fold && hasOutage) {
          traces.push({ ...common, name: outageLabel,
            y: fold.points.map((point) => point.corrupted_forecast_mw),
            line: { color: outageColor, width: 2.25, dash: "dashdot" }, marker: { size: 6, symbol: "triangle-up" },
            hovertemplate: hover(outageLabel) });
        }

        const selectedTraces: object[] = traces.map((trace, index) => ({
          ...trace, visible: traceVisibility.current[index] ? true : "legendonly",
        }));
        if (band) {
          const bandColor = hasOutage ? outageColor : forecastColor;
          const boundary = { ...common, mode: "lines", line: { color: bandColor, width: 1, dash: "dot" } };
          selectedTraces.push(
            { ...boundary, y: band.points.map((point) => point.lower_mw), name: "Lower interval bound",
              hovertemplate: hover("Lower bound"), visible: true },
            { ...boundary, y: band.points.map((point) => point.upper_mw), name: "Upper interval bound",
              hovertemplate: hover("Upper bound"), fill: "tonexty",
              fillcolor: hasOutage ? "rgba(184,184,247,0.18)" : "rgba(138,212,236,0.17)", visible: true },
          );
        }

        await library.newPlot(node, selectedTraces, {
          autosize: true,
          paper_bgcolor: "#171F28",
          plot_bgcolor: "#171F28",
          font: { family: "Instrument Sans Variable, system-ui, sans-serif", color: "#F2F5F8", size: 13 },
          margin: { l: compact ? 56 : 75, b: 52, t: 25, r: compact ? 9 : 22 },
          showlegend: false,
          hovermode: "x unified",
          dragmode: compact ? false : "zoom",
          xaxis: { type: "date", range: [fold.issue_at, lastTarget], tickformat: "%H:%M", nticks: compact ? 5 : 9,
            hoverformat: "%d %b %Y %H:%M UTC", gridcolor: "#34414E", linecolor: "#76899E",
            title: { text: "Hour ending (UTC)", standoff: 12 } },
          yaxis: { title: { text: `Demand (${unit})`, standoff: 9 }, tickformat: ",d", gridcolor: "#34414E",
            linecolor: "#76899E", zeroline: false, automargin: true },
          shapes,
          annotations: [{ xref: "x", yref: "paper", x: fold.issue_at, y: 1, yshift: 6,
            text: compact ? "Issue" : issueLabel, showarrow: false, xanchor: "left", align: "left",
            font: { color: "#AAB6C4", size: 12 } }],
        }, { responsive: true, displayModeBar: false, scrollZoom: false });

        if (!active) return;
        plotlyRef.current = library;
        const resizePlot = ({ matches }: MediaQueryListEvent) => {
          void library.relayout(node, {
            dragmode: matches ? false : "zoom",
            "xaxis.nticks": matches ? 5 : 9,
            "margin.l": matches ? 56 : 75,
            "margin.r": matches ? 9 : 22,
            "annotations[0].text": matches ? "Issue" : issueLabel,
          });
        };
        viewport.addEventListener("change", resizePlot);
        removeViewportListener = () => viewport.removeEventListener("change", resizePlot);
        setStatus("ready");
      } catch {
        if (active) setStatus("error");
      }
    }

    void drawChart(element);
    return () => {
      active = false;
      plotlyRef.current = null;
      removeViewportListener?.();
      plotly?.purge(element);
    };
  }, [fold, forecastLabel, hasOutage, hasShock, lastTarget, unit, attempt, band]);

  function toggleTrace(index: number) {
    if (!plotElement.current || !plotlyRef.current) return;
    const next = !visible[index];
    traceVisibility.current = visible.map((value, position) => position === index ? next : value);
    setVisible(traceVisibility.current);
    void plotlyRef.current.restyle(plotElement.current, { visible: next ? true : "legendonly" }, [index]);
  }

  function toggleBand() {
    if (!intervals) return;
    if (showBand) visibleBands.delete(intervals.pointRunId);
    else visibleBands.add(intervals.pointRunId);
    setShowBand(!showBand);
  }

  function resetChart() {
    if (!plotElement.current || !plotlyRef.current) return;
    void plotlyRef.current.relayout(plotElement.current, {
      "xaxis.range": [fold.issue_at, lastTarget], "yaxis.autorange": true,
    });
  }

  return (
    <section className="panel forecast-panel" aria-labelledby="forecast-chart-title">
      <header className="chart-heading">
        <h2 id="forecast-chart-title">Observed demand and forecast</h2>
        <div className="chart-actions" aria-label="Forecast chart controls">
          <button type="button" className="legend-button" aria-pressed={visible[0]} disabled={status !== "ready"}
            onClick={() => toggleTrace(0)}><span className="line-swatch observed-swatch" aria-hidden="true" />Observed demand</button>
          <button type="button" className="legend-button" aria-pressed={visible[1]} disabled={status !== "ready"}
            onClick={() => toggleTrace(1)}><span className="line-swatch forecast-swatch" aria-hidden="true" />{forecastLabel}</button>
          {hasShock && <button type="button" className="legend-button" aria-pressed={visible[2]} disabled={status !== "ready"}
            onClick={() => toggleTrace(2)}><span className="line-swatch simulated-swatch" aria-hidden="true" />Simulated scoring target</button>}
          {hasOutage && <button type="button" className="legend-button" aria-pressed={visible[2]} disabled={status !== "ready"}
            onClick={() => toggleTrace(2)}><span className="line-swatch outage-swatch" aria-hidden="true" />{outageLabel}</button>}
          {intervalFold && uncertainty.data && <button type="button" className="legend-button interval-toggle" aria-pressed={showBand} disabled={status !== "ready"}
            onClick={toggleBand}><span className={hasOutage ? "interval-swatch interval-swatch-outage" : "interval-swatch"} aria-hidden="true" />
            {showBand ? "Hide" : "Show"} nominal {number(uncertainty.data.nominal_percent)}% interval</button>}
          <button type="button" className="button reset-button" disabled={status !== "ready"} onClick={resetChart}>Reset view</button>
        </div>
      </header>
      {status === "loading" && <p className="chart-status" role="status">Rendering forecast chart…</p>}
      {status === "error" && <div className="chart-status"><p role="alert">The chart could not load. The exact values are available below.</p>
        <button type="button" className="button" onClick={() => {
          traceVisibility.current = [true, true, true]; setVisible(traceVisibility.current); setStatus("loading"); setAttempt(attempt + 1);
        }}>Retry chart</button></div>}
      <div ref={plotElement} className="forecast-plot" aria-hidden="true" />
      {intervals && <IntervalStatus {...uncertainty} unit={unit} fold={intervalFold} />}
      {band && <IntervalExactValues fold={band} unit={unit} />}
    </section>
  );
}
