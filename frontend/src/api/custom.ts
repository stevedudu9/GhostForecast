import type { InvestigationFinding } from "./investigator";
import type { ExplorationReport } from "./exploration";

export const customLimit = 393_216;

export type Config = {
  timestamp_column: string;
  target_column: string;
  unit: string;
  season: number;
  horizon: number;
  step: number;
  calibration_folds: number;
  evaluation_folds: number;
};

export type Point = { lead: number; target_at: string; observed: number; scoring_target: number;
  forecast: number; lower: number | null; upper: number | null; covered: boolean | null };
type Fold = { issue_at: string; cutoff_at: string; mae: number; points: Point[] };
type Interval = { coverage_percent: number; covered_count: number; score_count: number; coverage_deficit_pp: number;
  mean_width: number; mean_winkler: number };
export type Scenario = { id: string; label: string; family: "clean" | "outcome_shock" | "historical_outage" };
type CellIdentity = { model: string; scenario: string; score_count: number; evaluation_ms: number | null };
export type Cell = CellIdentity & (
  { status: "ready"; run_id: string; mae: number; clean_mae: number; signed_error: number; degradation_percent: number | null;
    within_tolerance: boolean | null; interval: Interval | null; folds: Fold[]; affected_count?: number }
  | { status: "unavailable"; reason: string; failed_issue_at: string | null }
);
export type CustomResult = {
  analysis_id: string;
  protocol: string; dataset_sha256: string; config: Config; rows: number; first_at: string; last_at: string;
  nominal_percent: number; tolerance_percent: number; models: Record<string, string>; scenarios: Scenario[];
  cells: Cell[]; final_issues: string[]; calibration_issues: string[]; last_calibration_target_at: string;
  calibration: Record<string, { rank: number | null; residual_count: number; radii: number[] | null; failed_issue_at: string | null }>;
  audit: { answer: InvestigationFinding[]; groups: { id: string; label: string; findings: InvestigationFinding[] }[];
    assumptions: string[] };
};

export type Job = { status: "running"; stage: string; completed: number; total: number }
  | { status: "cancelling"; stage: string }
  | { status: "ready"; result: CustomResult | ExplorationReport }
  | { status: "cancelled" | "failed" | "timed_out"; message: string }
  | { status: "discarded" };

const prefix = "/api/v1/custom";

async function customRequest<Result>(path: string, options: RequestInit): Promise<Result> {
  let response: Response;
  try {
    response = await fetch(`${prefix}/${path}`, { ...options, cache: "no-store" });
  } catch {
    throw new Error("The analysis service is unreachable. Check the connection and retry.");
  }
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    throw new Error(typeof payload.detail === "string" ? payload.detail : "The analysis service could not complete the request.");
  }
  return response.json();
}

export function listColumns(csv: string, signal: AbortSignal) {
  return customRequest<{ columns: string[] }>("columns", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ csv }), signal });
}

export function startJob(csv: string, config: Config, signal: AbortSignal) {
  return customRequest<{ token: string }>("job", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ csv, config }), signal });
}

export function getJob(token: string, signal: AbortSignal) {
  return customRequest<Job>("job", { headers: { Authorization: `Bearer ${token}` }, signal });
}

export function discardJob(token: string) {
  return customRequest<Job>("job", { method: "DELETE", headers: { Authorization: `Bearer ${token}` },
    keepalive: true, signal: AbortSignal.timeout(5000) });
}
