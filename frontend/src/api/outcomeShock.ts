import { fetchDemoResult, type Fold, type ForecastPoint } from "./baseline";

export const shockSeverities = [0, 10, 25] as const;
export type ShockSeverity = (typeof shockSeverities)[number];

export type MatchedComparison = {
  clean_mae_mw: number;
  stressed_mae_mw: number;
  mae_change_mw: number;
  degradation_percent: number | null;
  score_count: number;
  changed_target_count: number;
};

export type ShockPoint = ForecastPoint & { simulated_target_mw: number; target_changed: boolean };

export type ShockFold = Pick<Fold, "issue_at" | "train_end_at"> & {
  comparison: MatchedComparison;
  points: ShockPoint[];
};

export type OutcomeShockRun = {
  schema_version: number;
  run_id: string;
  baseline_run_id: string;
  config: {
    scenario_id: "outcome_shock";
    version: number;
    severity_percent: ShockSeverity;
    first_affected_lead: number;
    last_affected_lead: number;
    mae_tolerance_multiplier: number;
  };
  fold_count: number;
  summary: MatchedComparison;
  window_summary: MatchedComparison;
  within_tolerance: boolean;
  folds: ShockFold[];
};

export function fetchOutcomeShock(severity: ShockSeverity, signal: AbortSignal): Promise<OutcomeShockRun> {
  return fetchDemoResult(`/api/v1/demo/outcome-shock?severity_percent=${severity}`, "stress test", signal);
}

export function severityLabel(severity: ShockSeverity) {
  return severity === 0 ? "0%" : `+${severity}%`;
}
