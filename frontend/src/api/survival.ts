import { fetchDemoResult, type BaselineRun, type ModelId } from "./baseline";
import type { HistoricalOutageRun } from "./historicalOutage";
import type { OutcomeShockRun } from "./outcomeShock";

export const matrixMetrics = [
  { id: "mae", label: "Absolute MAE", description: "Lower MAE is better." },
  { id: "degradation", label: "Relative degradation", description: "Lower change from the model’s own clean MAE is better." },
  { id: "signed_error", label: "Signed forecast error", description: "Closest to zero has the least average bias. Negative values indicate underforecasting." },
] as const;

export type MatrixMetric = (typeof matrixMetrics)[number]["id"];

export type MatrixScenario = {
  id: string;
  label: string;
  family: "clean" | "outcome_shock" | "historical_outage";
  is_control: boolean;
};

export const scenarioFamilies = { clean: "Reference", outcome_shock: "Outcome shocks", historical_outage: "Historical input outages" };

export type MatrixScores = {
  clean_mae_mw: number;
  mae_mw: number;
  mae_change_mw: number;
  degradation_percent: number | null;
  signed_error_mw: number;
  within_tolerance: boolean | null;
};

export type MatrixCell = {
  scenario_id: string;
  status: "ready" | "not_run" | "unavailable";
  scores: MatrixScores | null;
  run_id: string | null;
  score_count: number;
  evaluation_ms: number | null;
  scoring_ms: number | null;
  failed_issue_at: string | null;
  reason: string | null;
  warnings: string[];
};

export type MatrixRow = {
  model_id: ModelId;
  label: string;
  cells: MatrixCell[];
  robustness: {
    expected_count: number;
    ready_count: number;
    exceeds_count: number;
    mean_mae_mw: number | null;
    worst_mae_mw: number | null;
    mean_degradation_percent: number | null;
    worst_degradation_percent: number | null;
    outage_evaluation_ms: number | null;
  };
};

export type SurvivalMatrixRun = {
  dataset: BaselineRun["dataset"];
  fold_count: number;
  horizon_hours: number;
  availability_lag_hours: number;
  expected_score_count: number;
  mae_tolerance_multiplier: number;
  scenarios: MatrixScenario[];
  rows: MatrixRow[];
  leaders: Record<string, Record<MatrixMetric, ModelId[]>>;
};

export type MatrixEvidenceRun = BaselineRun | OutcomeShockRun | HistoricalOutageRun;

export type MatrixEvidenceResponse = {
  cell: MatrixCell;
  scenario: MatrixScenario;
  run: MatrixEvidenceRun | null;
  peer_mae_mw: number | null;
  peer_fold_mae_mw: number[];
};

export function fetchSurvivalMatrix(signal: AbortSignal): Promise<SurvivalMatrixRun> {
  return fetchDemoResult("/api/v1/demo/survival", "survival matrix", signal);
}

export function fetchSurvivalEvidence(model: ModelId, scenario: string, signal: AbortSignal): Promise<MatrixEvidenceResponse> {
  return fetchDemoResult(`/api/v1/demo/survival/${model}/${encodeURIComponent(scenario)}`, "fold evidence", signal);
}

export function matrixValue(scores: MatrixScores | null, metric: MatrixMetric): number | null {
  if (!scores) return null;
  if (metric === "mae") return scores.mae_mw;
  if (metric === "degradation") return scores.degradation_percent;
  return scores.signed_error_mw;
}
