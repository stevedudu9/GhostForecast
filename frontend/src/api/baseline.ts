export type ForecastPoint = {
  lead_hour: number;
  target_at: string;
  actual_mw: number;
  forecast_mw: number;
};

export type Fold = {
  issue_at: string;
  train_end_at: string;
  mae_mw: number;
  points: ForecastPoint[];
};

export type BaselineRun = {
  schema_version: number;
  run_id: string;
  dataset: { id: string; sha256: string; source_url: string; retrieved_at: string; unit: string };
  config: {
    model_id: "seasonal_naive";
    season_hours: number;
    horizon_hours: number;
    step_hours: number;
    availability_lag_hours: number;
    seed: number;
  };
  summary: { mae_mw: number; score_count: number; fold_count: number };
  folds: Fold[];
};

export async function fetchDemoResult<Result>(path: string, runLabel: string, signal: AbortSignal): Promise<Result> {
  let response: Response;
  try {
    response = await fetch(path, { signal, cache: "no-store" });
  } catch {
    if (signal.reason?.name === "TimeoutError") {
      throw new Error(`The ${runLabel} request timed out. Retry in a moment.`);
    }
    throw new Error("Unable to reach the API. Start the backend, then retry.");
  }
  if (response.status === 503) {
    const error: { detail?: { message?: string } } = await response.json().catch(() => ({}));
    throw new Error(error.detail?.message ?? "The electricity demo file is unavailable. Prepare it and retry.");
  }
  if (!response.ok) {
    throw new Error(`The ${runLabel} could not be loaded. Check that the backend is running, then retry.`);
  }
  return response.json();
}

export function fetchBaseline(signal: AbortSignal): Promise<BaselineRun> {
  return fetchDemoResult("/api/v1/demo/baseline", "baseline", signal);
}
