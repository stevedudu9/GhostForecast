import { fetchDemoResult, type ModelId } from "./baseline";

export type IntervalContext = { model: ModelId; scenarioId: string; pointRunId: string };

export type IntervalMetrics = {
  score_count: number;
  covered_count: number;
  coverage_percent: number;
  coverage_deficit_pp: number;
  mean_width_mw: number;
  mean_winkler_mw: number;
};

export type IntervalPoint = {
  lead_hour: number;
  target_at: string;
  lower_mw: number;
  upper_mw: number;
  scoring_target_mw: number;
  covered: boolean;
  winkler_mw: number;
};

export type IntervalFold = { issue_at: string; metrics: IntervalMetrics; points: IntervalPoint[] };

export type IntervalEvaluation = {
  status: "ready" | "not_run" | "unavailable";
  nominal_percent: number;
  expected_score_count: number;
  expected_calibration_residuals: number;
  reason: string | null;
  point_run_id: string | null;
  calibration_run_id: string | null;
  calibration_residual_count: number;
  calibration_evaluation_ms: number | null;
  calibration_failed_issue_at: string | null;
  scoring_ms: number | null;
  metrics: IntervalMetrics | null;
  folds: IntervalFold[];
};

export const intervalReliabilityNote =
  "Coverage is measured on these folds. Time dependence and distribution shifts can weaken conformal guarantees.";

export function fetchIntervals(model: ModelId, scenarioId: string, signal: AbortSignal): Promise<IntervalEvaluation> {
  return fetchDemoResult(`/api/v1/demo/survival/${model}/${encodeURIComponent(scenarioId)}/intervals`, "prediction intervals", signal);
}
