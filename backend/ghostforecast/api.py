from fastapi import FastAPI, HTTPException

from .data import DemoDataError, load_demo_dataset
from .evaluation import BaselineRun, run_demo_baseline
from .scenarios import OutcomeShockRun, OutcomeShockSeverity, run_outcome_shock

app = FastAPI(title="GhostForecast")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/v1/demo/baseline")
def demo_baseline() -> BaselineRun:
    try:
        dataset = load_demo_dataset()
    except DemoDataError as error:
        raise HTTPException(
            status_code=503, detail={"code": error.code, "message": str(error)}
        ) from error
    return run_demo_baseline(dataset)


@app.get("/api/v1/demo/outcome-shock")
def demo_outcome_shock(severity_percent: OutcomeShockSeverity) -> OutcomeShockRun:
    return run_outcome_shock(demo_baseline(), severity_percent)
