from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder

from .calibration import CalibrationResults
from .comparison import DemoModelResults, EvaluatedModel, EvaluatedOutage, EvaluatedShock
from .data import DemoDataError, DemoDataset, load_demo_dataset
from .evaluation import BaselineRun, run_demo_baseline
from .intervals import IntervalEvaluation
from .investigator import PATH, InvalidInvestigation, investigate, parse_investigation
from .models import ModelId
from .outages import InputOutagePreset
from .scenarios import OutcomeShockRun, OutcomeShockSeverity, run_outcome_shock
from .scenario_http import DEMO_PATHS, SavedScenarioAPI
from .survival import SCENARIO_BY_ID, CellEvidence, SurvivalMatrix, build_survival_matrix, survival_evidence, survival_intervals

app = FastAPI(title="GhostForecast")
model_results = DemoModelResults()
calibration_results = CalibrationResults()
saved_scenarios = SavedScenarioAPI()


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


@app.get("/api/v1/demo/survival")
def demo_survival_matrix() -> SurvivalMatrix:
    return build_survival_matrix(_verified_dataset(), model_results, calibration_results)


@app.get("/api/v1/demo/survival/{model_id}/{scenario_id}")
def demo_survival_evidence(model_id: ModelId, scenario_id: str) -> CellEvidence:
    scenario = SCENARIO_BY_ID.get(scenario_id)
    if scenario is None:
        raise HTTPException(status_code=422, detail="Unknown frozen scenario.")
    return survival_evidence(_verified_dataset(), model_results, model_id, scenario)


@app.get("/api/v1/demo/survival/{model_id}/{scenario_id}/intervals")
def demo_survival_intervals(model_id: ModelId, scenario_id: str) -> IntervalEvaluation:
    scenario = SCENARIO_BY_ID.get(scenario_id)
    if scenario is None:
        raise HTTPException(status_code=422, detail="Unknown frozen scenario.")
    return survival_intervals(_verified_dataset(), model_results, calibration_results, model_id, scenario)


@app.get(PATH)
def demo_investigator(request: Request) -> dict:
    if len(request.scope["query_string"]) > 384:
        raise HTTPException(status_code=414, detail="The Investigator query is too long.")
    try:
        query = parse_investigation(request.query_params.multi_items(), ModelId, SCENARIO_BY_ID)
    except InvalidInvestigation as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    dataset = _verified_dataset()
    matrix = jsonable_encoder(build_survival_matrix(dataset, model_results, calibration_results))

    def load_cell(model: str, scenario: str) -> dict:
        return jsonable_encoder(survival_evidence(dataset, model_results, ModelId(model), SCENARIO_BY_ID[scenario]))

    return investigate(matrix, load_cell, query, getattr(request.app.state, "investigator_provider", None))


@app.post(DEMO_PATHS[0])
@app.post(DEMO_PATHS[1])
async def demo_exploration(request: Request):
    def matrix_loader() -> dict:
        return jsonable_encoder(demo_survival_matrix())

    def load_cell(path: str) -> dict:
        parts = path.split("/")
        model = ModelId(parts[5])
        result = demo_survival_intervals(model, "clean") if parts[-1] == "intervals" else demo_survival_evidence(model, "clean")
        return jsonable_encoder(result)

    return await saved_scenarios.handle(request, matrix_loader, load_cell)
