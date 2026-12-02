import { fetchDemoResult, type BaselineRun, type ModelId } from "./baseline";
import type { HistoricalOutageRun, OutagePreset } from "./historicalOutage";
import type { OutcomeShockRun, ShockSeverity } from "./outcomeShock";

export const modelChoices = [
  { id: "seasonal_naive", label: "Seasonal Naive (weekly)" },
  { id: "auto_ets", label: "AutoETS" },
  { id: "auto_arima", label: "AutoARIMA" },
  { id: "lightgbm", label: "LightGBM" },
  { id: "chronos_bolt", label: "Chronos-Bolt Small" },
] as const;

export const challengerIds = modelChoices.filter(({ id }) => id !== "seasonal_naive").map(({ id }) => id);

export type ModelExecution = {
  model_id: ModelId;
  label: string;
  dataset_sha256: string;
  status: "ready" | "unavailable";
  evaluation_ms: number;
  score_count: number;
  expected_score_count: number;
  failed_issue_at: string | null;
  warnings: string[];
  failure_reason?: string | null;
};

export type SignedErrors = { mean_forecast_error_mw: number; overforecast_count: number; score_count: number };

export type ShockDiagnostics = {
  clean: SignedErrors;
  stressed: SignedErrors;
  affected_clean: SignedErrors;
  affected_stressed: SignedErrors;
  affected_improved_count: number;
  affected_worsened_count: number;
};

export type EvaluatedModel = { execution: ModelExecution; run: BaselineRun | null; signed_errors: SignedErrors | null };
export type EvaluatedShock = {
  execution: ModelExecution;
  scoring_ms: number | null;
  outcome: OutcomeShockRun | null;
  diagnostics: ShockDiagnostics | null;
};

export type EvaluatedOutage = {
  execution: ModelExecution;
  scoring_ms: number | null;
  outcome: HistoricalOutageRun | null;
};

export type ModelEntries<Result> = Partial<Record<ModelId,
  { kind: "running" } | { kind: "error"; message: string } | { kind: "loaded"; result: Result }
>>;

export function fetchCleanModel(model: ModelId, signal: AbortSignal): Promise<EvaluatedModel> {
  return fetchDemoResult(`/api/v1/demo/models/${model}`, "model evaluation", signal);
}

export function fetchShockModel(model: ModelId, severity: ShockSeverity, signal: AbortSignal): Promise<EvaluatedShock> {
  return fetchDemoResult(`/api/v1/demo/models/${model}/outcome-shock?severity_percent=${severity}`, "stress test", signal);
}

export function fetchOutageModel(model: ModelId, preset: OutagePreset, signal: AbortSignal): Promise<EvaluatedOutage> {
  return fetchDemoResult(`/api/v1/demo/models/${model}/historical-outage?preset=${preset}`, "historical outage", signal);
}
