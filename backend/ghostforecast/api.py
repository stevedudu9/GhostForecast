from fastapi import FastAPI, HTTPException

from .comparison import DemoModelResults, EvaluatedModel, EvaluatedOutage, EvaluatedShock
from .data import DemoDataError, DemoDataset, load_demo_dataset
from .evaluation import BaselineRun, run_demo_baseline
from .models import ModelId
from .outages import InputOutagePreset
from .scenarios import OutcomeShockRun, OutcomeShockSeverity, run_outcome_shock

app = FastAPI(title="GhostForecast")
model_results = DemoModelResults()


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


def _verified_dataset() -> DemoDataset:
    try:
        return load_demo_dataset()
    except DemoDataError as error:
        raise HTTPException(
            status_code=503, detail={"code": error.code, "message": str(error)}
        ) from error


@app.get("/api/v1/demo/baseline")
def demo_baseline() -> BaselineRun:
    return run_demo_baseline(_verified_dataset())


@app.get("/api/v1/demo/outcome-shock")
def demo_outcome_shock(severity_percent: OutcomeShockSeverity) -> OutcomeShockRun:
    return run_outcome_shock(demo_baseline(), severity_percent)


@app.get("/api/v1/demo/models/{model_id}")
def demo_model(model_id: ModelId) -> EvaluatedModel:
    return model_results.evaluate(_verified_dataset(), model_id)


@app.get("/api/v1/demo/models/{model_id}/outcome-shock")
def demo_model_outcome_shock(model_id: ModelId, severity_percent: OutcomeShockSeverity) -> EvaluatedShock:
    return model_results.shock(_verified_dataset(), model_id, severity_percent)


@app.get("/api/v1/demo/models/{model_id}/historical-outage")
def demo_model_historical_outage(model_id: ModelId, preset: InputOutagePreset) -> EvaluatedOutage:
    return model_results.historical_outage(_verified_dataset(), model_id, preset)
