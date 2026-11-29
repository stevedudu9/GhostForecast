import { useEffect, useState } from "react";
import { fetchIntervals, intervalReliabilityNote, type IntervalContext, type IntervalEvaluation, type IntervalFold } from "../../api/intervals";
import { duration } from "./ModelComparison";
import { metric, number, timeUtc } from "./format";

const loadedIntervals = new Map<string, IntervalEvaluation>();

export function useChartIntervals(context?: IntervalContext) {
  const model = context?.model;
  const scenario = context?.scenarioId;
  const run = context?.pointRunId;
  const [data, setData] = useState<IntervalEvaluation | null>(() => loadedIntervals.get(run ?? "") ?? null);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!model || !scenario || !run) return;
    const previous = loadedIntervals.get(run);
    if (previous) {
      setData(previous);
      return;
    }
    const request = new AbortController();
    const signal = AbortSignal.any([request.signal, AbortSignal.timeout(20_000)]);
    void fetchIntervals(model, scenario, signal).then((result) => {
      if (request.signal.aborted) return;
      if (result.point_run_id && result.point_run_id !== run) {
        setError("The interval result belongs to a different forecast run. Reload this comparison.");
        return;
      }
      if (result.status === "ready") loadedIntervals.set(run, result);
      setData(result);
    }).catch((reason: unknown) => {
      if (!request.signal.aborted) setError(reason instanceof Error ? reason.message : "Unable to load prediction intervals.");
    });
    return () => request.abort();
  }, [model, scenario, run, attempt]);

  return { data, error, retry: () => { setError(null); setData(null); setAttempt(attempt + 1); } };
}

export function IntervalStatus({ data, error, retry, unit, fold }: {
  data: IntervalEvaluation | null;
  error: string | null;
  retry: () => void;
  unit: string;
  fold?: IntervalFold;
}) {
  const metrics = data?.metrics;
  return (
    <div className="interval-status" aria-label="Interval reliability">
      {metrics && data ? <>
        <p><strong>Nominal {number(data.nominal_percent)}% per lead.</strong> Full-run coverage <strong>{metric(metrics.coverage_percent)}%</strong>
          {" "}({number(metrics.covered_count)} / {number(metrics.score_count)}). Shortfall {metric(metrics.coverage_deficit_pp)} pp.</p>
        <p>Mean width {metric(metrics.mean_width_mw)} {unit}. Mean Winkler score {metric(metrics.mean_winkler_mw)} {unit}.
          {fold && ` Selected fold coverage ${metric(fold.metrics.coverage_percent)}% (${number(fold.metrics.covered_count)} / ${number(fold.metrics.score_count)}).`}</p>
        <p>{intervalReliabilityNote}</p>
        <details>
          <summary>Calibration and scoring details</summary>
          <p>{number(data.calibration_residual_count)} earlier clean residuals.
            {data.calibration_evaluation_ms !== null && ` Calibration evaluation ${duration(data.calibration_evaluation_ms)}.`}
            {data.scoring_ms !== null && ` Interval scoring ${duration(data.scoring_ms)}.`}</p>
        </details>
      </> : <>
        <p role="status">{error ?? (data ? `Intervals ${data.status === "not_run" ? "not prepared" : "unavailable"}. ${data.reason ?? ""}`
          : "Loading prediction intervals…")}</p>
        {data?.calibration_failed_issue_at && <p>Calibration stopped at {timeUtc(data.calibration_failed_issue_at)} UTC
          {" "}with {number(data.calibration_residual_count)} of {number(data.expected_calibration_residuals)} residuals.</p>}
        {(error || data) && <button type="button" className="button" onClick={retry}>Reload intervals</button>}
      </>}
    </div>
  );
}

export function IntervalExactValues({ fold, unit }: { fold: IntervalFold; unit: string }) {
  return (
    <details className="interval-values">
      <summary>Exact interval bounds</summary>
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Exact interval values, scrollable">
        <table>
          <thead><tr><th scope="col">Hour ending (UTC)</th><th scope="col">Lower bound ({unit})</th>
            <th scope="col">Upper bound ({unit})</th><th scope="col">Scoring target ({unit})</th><th scope="col">Covered</th></tr></thead>
          <tbody>{fold.points.map((point) => <tr key={point.target_at}>
            <th scope="row">{timeUtc(point.target_at)}</th><td>{metric(point.lower_mw)}</td><td>{metric(point.upper_mw)}</td>
            <td>{metric(point.scoring_target_mw)}</td><td>{point.covered ? "Yes" : "No"}</td>
          </tr>)}</tbody>
        </table>
      </div>
    </details>
  );
}
