from dataclasses import asdict
from typing import Annotated

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, field_validator, model_validator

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
from .vulnerability_http import SEARCH_ID, SearchCache
from .vulnerability import (
    DEFAULT_MODEL_IDS,
    DEFAULT_INCLUDE_INTERVALS,
    DEFAULT_SEVERITY_GRID,
    DEFAULT_WINDOW_GRID,
    MAX_CELLS,
    MAX_SEVERITY_ENTRIES,
    MAX_WINDOW_ENTRIES,
    SEVERITY_MAX,
    SEVERITY_MIN,
    LEAD_MAX,
    LEAD_MIN,
    VulnerabilityGrid,
    SavedSearchUnavailable,
    VulnerabilityGridError,
    VulnerabilitySearchResult,
    WindowSpec,
    run_vulnerability_search,
)

app = FastAPI(title="GhostForecast")
model_results = DemoModelResults()
calibration_results = CalibrationResults()
saved_scenarios = SavedScenarioAPI()
vulnerability_cache = SearchCache()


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
    if len(request.scope["query_string"]) > 512:
        raise HTTPException(status_code=414, detail="The Investigator query is too long.")
    try:
        query = parse_investigation(request.query_params.multi_items(), ModelId, SCENARIO_BY_ID)
    except InvalidInvestigation as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    dataset = _verified_dataset()
    matrix = jsonable_encoder(build_survival_matrix(dataset, model_results, calibration_results))

    def load_cell(model: str, scenario: str) -> dict:
        return jsonable_encoder(survival_evidence(dataset, model_results, ModelId(model), SCENARIO_BY_ID[scenario]))

    # Optional vulnerability search result — provided when the caller supplies a search_id
    # that matches a cached result stored on app.state.
    return investigate(
        matrix, load_cell, query,
        getattr(request.app.state, "investigator_provider", None),
        vulnerability_result=vulnerability_cache.get(query.search_id),
    )


# ---------------------------------------------------------------------------
# Vulnerability search — Pydantic request / response models
# ---------------------------------------------------------------------------


class WindowSpecRequest(BaseModel):
    first_lead: int
    last_lead: int


class VulnerabilitySearchRequest(BaseModel):
    model_ids: list[ModelId]
    severity_grid: list[int]
    window_grid: list[WindowSpecRequest]
    include_intervals: bool = True

    @field_validator("model_ids")
    @classmethod
    def _nonempty_models(cls, v: list[ModelId]) -> list[ModelId]:
        if not v:
            raise ValueError("At least one model_id is required.")
        return v

    @field_validator("severity_grid")
    @classmethod
    def _valid_severity_grid(cls, v: list[int]) -> list[int]:
        if not v:
            raise ValueError("At least one severity entry is required.")
        if len(v) > MAX_SEVERITY_ENTRIES:
            raise ValueError(f"severity_grid has {len(v)} entries; maximum is {MAX_SEVERITY_ENTRIES}.")
        for idx, s in enumerate(v):
            if not (SEVERITY_MIN <= s <= SEVERITY_MAX):
                raise ValueError(f"severity_grid[{idx}]={s} is outside [{SEVERITY_MIN}, {SEVERITY_MAX}].")
        return v

    @field_validator("window_grid")
    @classmethod
    def _valid_window_grid(cls, v: list[WindowSpecRequest]) -> list[WindowSpecRequest]:
        if not v:
            raise ValueError("At least one window entry is required.")
        if len(v) > MAX_WINDOW_ENTRIES:
            raise ValueError(f"window_grid has {len(v)} entries; maximum is {MAX_WINDOW_ENTRIES}.")
        for idx, w in enumerate(v):
            if not (LEAD_MIN <= w.first_lead <= w.last_lead <= LEAD_MAX):
                raise ValueError(
                    f"window_grid[{idx}]=({w.first_lead},{w.last_lead}) is invalid; "
                    f"require {LEAD_MIN} ≤ first_lead ≤ last_lead ≤ {LEAD_MAX}."
                )
        return v

    @model_validator(mode="after")
    def _check_product_size(self) -> "VulnerabilitySearchRequest":
        n_sev = len(self.severity_grid)
        n_win = len(self.window_grid)
        if n_sev * n_win > MAX_CELLS:
            raise ValueError(
                f"The grid produces {n_sev * n_win} cells "
                f"({n_sev} × {n_win}); maximum is {MAX_CELLS}."
            )
        return self


class VulnerabilitySearchDefaults(BaseModel):
    severity_grid: tuple[int, ...]
    window_grid: tuple[tuple[int, int], ...]
    default_model_ids: tuple[str, ...]
    include_intervals: bool


# ---------------------------------------------------------------------------
# Vulnerability search endpoints
# ---------------------------------------------------------------------------


@app.post("/api/v1/demo/vulnerability-search")
def demo_vulnerability_search(
    body: VulnerabilitySearchRequest,
) -> VulnerabilitySearchResult:
    dataset = _verified_dataset()
    grid = VulnerabilityGrid(
        model_ids=tuple(body.model_ids),
        severity_grid=tuple(body.severity_grid),
        window_grid=tuple(WindowSpec(w.first_lead, w.last_lead) for w in body.window_grid),
        include_intervals=body.include_intervals,
    )
    try:
        result = run_vulnerability_search(grid, model_results, dataset, calibration_results)
    except VulnerabilityGridError as error:
        raise HTTPException(status_code=422, detail={"errors": error.errors}) from error
    except SavedSearchUnavailable as error:
        raise HTTPException(status_code=503, detail={"code": "DEMO_UNAVAILABLE", "message": str(error)}) from error
    vulnerability_cache.put(result)
    return result


@app.get("/api/v1/demo/vulnerability-search")
def demo_vulnerability_evidence(search_id: str) -> dict:
    if not SEARCH_ID.fullmatch(search_id):
        raise HTTPException(status_code=422, detail="Supply a valid search ID.")
    result = vulnerability_cache.get(search_id)
    if result is None:
        raise HTTPException(status_code=404, detail="This search result is no longer available. Run the grid again.")
    return asdict(result)


@app.get("/api/v1/demo/vulnerability-search/defaults")
def demo_vulnerability_search_defaults() -> VulnerabilitySearchDefaults:
    return VulnerabilitySearchDefaults(
        severity_grid=DEFAULT_SEVERITY_GRID,
        window_grid=tuple((w[0], w[1]) for w in DEFAULT_WINDOW_GRID),
        default_model_ids=tuple(mid.value for mid in DEFAULT_MODEL_IDS),
        include_intervals=DEFAULT_INCLUDE_INTERVALS,
    )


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
