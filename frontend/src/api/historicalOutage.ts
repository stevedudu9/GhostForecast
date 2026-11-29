import type { Fold, ForecastPoint } from "./baseline";
import type { SignedErrors } from "./modelComparison";
import type { MatchedComparison } from "./outcomeShock";

export const outagePresets = [
  { id: "none", label: "No outage (0 h)", hours: 0, endAge: 0 },
  { id: "recent_6h", label: "Most recent 6 h", hours: 6, endAge: 0 },
  { id: "recent_24h", label: "Most recent 24 h", hours: 24, endAge: 0 },
  { id: "weekly_reference_24h", label: "Weekly reference (24 h)", hours: 24, endAge: 143 },
] as const;

export type OutagePreset = (typeof outagePresets)[number]["id"];

export type OutageFold = Pick<Fold, "issue_at" | "train_end_at"> & {
  comparison: MatchedComparison;
  points: (ForecastPoint & { corrupted_forecast_mw: number })[];
  history: { timestamp_at: string; observed_mw: number; input_mw: number; masked: boolean }[];
};

export type HistoricalOutageRun = {
  schema_version: number;
  run_id: string;
  baseline_run_id: string;
  config: {
    scenario_id: "historical_input_outage";
    version: number;
    preset: OutagePreset;
    duration_hours: number;
    end_hours_before_cutoff: number;
    fill_policy: "last_observed_value_before_window";
    mae_tolerance_multiplier: number;
  };
  fold_count: number;
  summary: MatchedComparison;
  clean_signed_errors: SignedErrors;
  corrupted_signed_errors: SignedErrors;
  within_tolerance: boolean;
  folds: OutageFold[];
};

export function outageLabel(preset: OutagePreset) {
  return outagePresets.find((option) => option.id === preset)?.label ?? preset;
}
