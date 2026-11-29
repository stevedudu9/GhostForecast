import { useEffect, useState } from "react";

type HealthState = "checking" | "connected" | "unavailable";

const healthMessages: Record<HealthState, string> = {
  checking: "Checking API connection…",
  connected: "API connected",
  unavailable: "API unavailable. Start the backend and retry.",
};

export default function App() {
  const [health, setHealth] = useState<HealthState>("checking");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(5000)]);

    async function checkHealth() {
      try {
        const response = await fetch("/api/health", { signal });
        if (!response.ok) {
          throw new Error("API request failed");
        }

        const result: { status?: string } = await response.json();
        if (!controller.signal.aborted) {
          setHealth(result.status === "ok" ? "connected" : "unavailable");
        }
      } catch {
        if (!controller.signal.aborted) {
          setHealth("unavailable");
        }
      }
    }

    void checkHealth();
    return () => controller.abort();
  }, [attempt]);

  return (
    <main className="mx-auto max-w-4xl px-6 py-16 sm:px-8">
      <h1 className="text-4xl font-semibold tracking-tight">GhostForecast</h1>
      <p className="mt-3 text-lg text-[#aab6c4]">
        Break your forecasts before reality does.
      </p>
      <div className="mt-8 border-t border-[#3f4c5c] pt-5">
        <p role="status">{healthMessages[health]}</p>
        {health === "unavailable" && (
          <button
            className="mt-3 min-h-11 rounded-md bg-[#e8b578] px-4 font-medium text-[#11161d] focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#e8b578]"
            type="button"
            onClick={() => {
              setHealth("checking");
              setAttempt((previous) => previous + 1);
            }}
          >
            Retry
          </button>
        )}
      </div>
    </main>
  );
}
