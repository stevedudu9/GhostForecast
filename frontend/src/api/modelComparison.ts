import { fetchDemoResult, type BaselineRun, type ModelId } from "./baseline";
import type { OutcomeShockRun, ShockSeverity } from "./outcomeShock";

export const modelChoices = [
  { id: "seasonal_naive", label: "Seasonal Naive (weekly)" },
  { id: "auto_ets", label: "AutoETS" },
  { id: "auto_arima", label: "AutoARIMA" },
] as const;

export const challengerIds = ["auto_ets", "auto_arima"] as const;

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
};

export type EvaluatedModel = { execution: ModelExecution; run: BaselineRun | null };
export type EvaluatedShock = { execution: ModelExecution; scoring_ms: number | null; outcome: OutcomeShockRun | null };

export type ModelEntries<Result> = Partial<Record<ModelId,
  { kind: "running" } | { kind: "error"; message: string } | { kind: "loaded"; result: Result }
>>;

export function fetchCleanModel(model: ModelId, signal: AbortSignal): Promise<EvaluatedModel> {
  return fetchDemoResult(`/api/v1/demo/models/${model}`, "model evaluation", signal);
}

export function fetchShockModel(model: ModelId, severity: ShockSeverity, signal: AbortSignal): Promise<EvaluatedShock> {
  return fetchDemoResult(`/api/v1/demo/models/${model}/outcome-shock?severity_percent=${severity}`, "stress test", signal);
}
