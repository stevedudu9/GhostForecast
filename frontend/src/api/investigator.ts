import { fetchDemoResult, type ModelId } from "./baseline";

export const questions = [
  { id: "reliability", label: "Which model is most reliable?" },
  { id: "model_failure", label: "Why did this model fail?" },
  { id: "outages", label: "Which model should I use during data outages?" },
  { id: "intervals", label: "Can I trust my prediction intervals?" },
  { id: "vulnerability", label: "What is my biggest forecasting vulnerability?" },
] as const;

export const priorities = [
  { id: "clean_accuracy", label: "Clean accuracy" },
  { id: "worst_stressed_accuracy", label: "Worst-case stressed accuracy" },
  { id: "uncertainty", label: "Uncertainty reliability" },
  { id: "efficiency", label: "Computational efficiency" },
  { id: "scenario", label: "Performance under the selected scenario" },
] as const;

export type Investigation = {
  question: (typeof questions)[number]["id"];
  priority: (typeof priorities)[number]["id"];
  model: ModelId;
  scenario: string;
  mode: "deterministic" | "provider";
  search_id?: string;
};

export type InvestigationFinding = {
  id: string;
  kind: "observed" | "recommendation" | "explanation" | "unavailable";
  title: string;
  text: string;
  sources: string[];
};

export type EvidenceSource = {
  model_id: ModelId;
  model_label: string;
  scenario_id: string;
  scenario_label: string;
  run_id: string | null;
  issue_at: string | null;
  interval: { calibration_run_id: string } | null;
};

export type InvestigationReport = {
  query: Investigation;
  models: { id: ModelId; label: string }[];
  scenarios: { id: string; label: string }[];
  provider_available: boolean;
  mode: "deterministic" | "provider_assisted";
  fallback: string | null;
  assumptions: string[];
  answer: InvestigationFinding[];
  groups: { id: string; label: string; findings: InvestigationFinding[] }[];
  evidence: Record<string, EvidenceSource>;
};

export function fetchInvestigation(selection: Partial<Investigation> & { search_id?: string }, signal: AbortSignal): Promise<InvestigationReport> {
  const params: Record<string, string> = {};
  for (const [k, v] of Object.entries(selection)) {
    if (v !== undefined) params[k] = String(v);
  }
  const query = new URLSearchParams(params).toString();
  return fetchDemoResult(`/api/v1/demo/investigator${query ? `?${query}` : ""}`, "Investigator report", signal);
}
