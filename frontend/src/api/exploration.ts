import type { CustomResult } from "./custom";

export type StructuredScenario =
  | { version: 1; kind: "multiplicative" | "additive"; severity: number; unit: string; first_lead: number; last_lead: number }
  | { version: 1; kind: "historical_outage"; newest_age_hours: number; duration_hours: number };

export type Preview = { scenario: StructuredScenario; confirmation: string; mode: "offline" | "provider" };
export type ExplorationReport = Pick<CustomResult, "models" | "scenarios" | "cells" | "audit" | "calibration" | "nominal_percent" | "tolerance_percent">
  & { unit: string; scenario: StructuredScenario; dataset_sha256: string; horizon: number; fold_count: number };

export async function requestExploration<Result>(action: "preview" | "run", payload: object, reference?: string): Promise<Result> {
  const headers = { "Content-Type": "application/json", ...(reference ? { Authorization: `Bearer ${reference}` } : {}) };
  const section = reference ? "custom" : "demo";
  let response: Response;
  try {
    response = await fetch(`/api/v1/${section}/exploration/${action}`, {
      method: "POST", headers, body: JSON.stringify(payload), cache: "no-store", signal: AbortSignal.timeout(15_000),
    });
  } catch {
    throw new Error("The scenario request could not reach the server. Try again.");
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) throw new Error(typeof data?.detail === "string" ? data.detail : (data?.detail?.message ?? "The scenario request failed."));
  if (data === null) throw new Error("The server returned an invalid scenario response.");
  return data;
}
