"""Small same-origin HTTP endpoints for the saved electricity scenario workflow."""

import asyncio
import hashlib
import json
from collections.abc import Callable

from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.requests import ClientDisconnect, Request
from starlette.responses import JSONResponse

from .scenario_compiler import PreviewSigner, ScenarioContext, ScenarioError, ScenarioProvider, ScenarioUnsupported, canonical
from .scenario_results import exploration_report, scored_cell, unavailable


DEMO_PREFIX = "/api/v1/demo/exploration"
DEMO_PATHS = (f"{DEMO_PREFIX}/preview", f"{DEMO_PREFIX}/run")
MAX_SCENARIO_BODY = 4_096


def unique_object(items: list[tuple]) -> dict:
    value = dict(items)
    if len(value) != len(items):
        raise ValueError("Duplicate JSON fields")
    return value


async def read_json(request: Request, fields: set[str], limit: int = MAX_SCENARIO_BODY) -> dict:
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        raise HTTPException(415, "Send an application/json request from the scenario workspace.")
    length = request.headers.get("content-length")
    if length is not None and (not length.isascii() or not length.isdecimal() or len(length) > 7 or int(length) > limit):
        raise HTTPException(413, "The request exceeds the allowed byte limit.")
    body = bytearray()
    try:
        async with asyncio.timeout(5):
            async for part in request.stream():
                if len(body) + len(part) > limit:
                    raise HTTPException(413, "The request exceeds the allowed byte limit.")
                body.extend(part)
    except TimeoutError as error:
        raise HTTPException(408, "The request timed out. Try again.") from error
    except ClientDisconnect as error:
        raise HTTPException(400, "The request was interrupted.") from error
    try:
        value = json.loads(body.decode("utf-8"), object_pairs_hook=unique_object)
    except (ValueError, RecursionError) as error:
        raise HTTPException(400, "Send valid UTF-8 JSON with unique keys.") from error
    if type(value) is not dict or set(value) != fields:
        raise HTTPException(422, "Send only the required request fields.")
    return value


def scenario_http_error(error: ScenarioError) -> HTTPException:
    return HTTPException(409 if isinstance(error, ScenarioUnsupported) else 422, str(error))


def _saved_cell(model: str, evidence: dict, intervals: dict) -> dict:
    run = evidence.get("run")
    scores = evidence["cell"].get("scores")
    if not run or not scores:
        return unavailable(model, "clean", "The saved clean reference is unavailable.")
    calibrated = intervals.get("metrics") if intervals.get("point_run_id") == run["run_id"] else None
    bounds_by_key = {(fold["issue_at"], point["lead_hour"], point["target_at"]): point
                     for fold in intervals.get("folds", ()) for point in fold["points"]} if calibrated else {}
    folds = []
    for fold in run["folds"]:
        points = []
        for point in fold["points"]:
            lead, target_at = point["lead_hour"], point["target_at"]
            bounds = bounds_by_key.get((fold["issue_at"], lead, target_at), {})
            points.append({"lead": lead, "target_at": target_at, "observed": point["actual_mw"], "scoring_target": point["actual_mw"],
                           "forecast": point["forecast_mw"], "lower": bounds.get("lower_mw"), "upper": bounds.get("upper_mw"),
                           "covered": bounds.get("covered"), "interval_width": bounds.get("width_mw")})
        folds.append({"issue_at": fold["issue_at"], "cutoff_at": fold["train_end_at"], "mae": fold["mae_mw"], "points": points})
    return {"model": model, "scenario": "clean", "status": "ready", "run_id": run["run_id"], "mae": scores["mae_mw"],
            "clean_mae": scores["mae_mw"], "signed_error": scores["signed_error_mw"], "degradation_percent": None,
            "within_tolerance": None, "evaluation_ms": evidence["cell"]["evaluation_ms"], "score_count": evidence["cell"]["score_count"],
            "interval": {**calibrated, "mean_width": calibrated["mean_width_mw"], "mean_winkler": calibrated["mean_winkler_mw"]} if calibrated else None,
            "folds": folds}


def run_saved_exploration(matrix: dict, loader: Callable[[str], dict], scenario: dict) -> dict:
    models = {row["model_id"]: row["label"] for row in matrix["rows"]}
    clean, calibration = [], {}
    for model in models:
        path = f"/api/v1/demo/survival/{model}/clean"
        evidence, intervals = loader(path), loader(f"{path}/intervals")
        clean.append(_saved_cell(model, evidence, intervals))
        calibration[model] = {"run_id": intervals.get("calibration_run_id"),
                              "residual_count": intervals.get("calibration_residual_count", 0),
                              "failed_issue_at": intervals.get("calibration_failed_issue_at"), "rank": None}
    meta = {"dataset_sha256": matrix["dataset"]["sha256"], "unit": matrix["dataset"]["unit"],
            "horizon": matrix["horizon_hours"], "fold_count": matrix["fold_count"], "models": models, "calibration": calibration}
    return exploration_report(meta, scenario, clean, [scored_cell(cell, scenario) for cell in clean])


def _saved_context(matrix: dict) -> ScenarioContext:
    dataset, horizon = matrix["dataset"], matrix["horizon_hours"]
    uncertainty = matrix.get("uncertainty", {})
    clean = {}
    for row in matrix["rows"]:
        model = row["model_id"]
        cell = next(item for item in row["cells"] if item["scenario_id"] == "clean")
        profile = uncertainty.get(model, {}).get("clean", {})
        clean[model] = (cell.get("run_id"), profile.get("calibration_run_id"))
    reference = hashlib.sha256(canonical({"dataset": dataset["sha256"], "horizon": horizon,
                                          "fold_count": matrix["fold_count"], "clean": clean})).hexdigest()
    return ScenarioContext(f"demo:{reference}", dataset["unit"], horizon, False)


class SavedScenarioAPI:
    def __init__(self, *, provider: ScenarioProvider | None = None, production: bool = False, https: bool = False) -> None:
        self.signer = PreviewSigner()
        self.provider = provider
        self.production = production
        self.https = https
        self.slots = asyncio.Semaphore(1)

    async def handle(self, request: Request, matrix_loader: Callable[[], dict], loader: Callable[[str], dict]) -> JSONResponse:
        origin = request.headers.get("origin")
        expected = f"{'https' if self.https else request.url.scheme}://{request.url.netloc}"
        if request.headers.get("sec-fetch-site") == "cross-site" or (self.production and origin != expected):
            raise HTTPException(403, "Use the same-origin scenario workspace.")
        if request.scope["query_string"]:
            raise HTTPException(422, "The scenario endpoints do not accept query parameters.")
        if self.slots.locked():
            raise HTTPException(429, "The scenario workspace is busy. Try again in a moment.")
        preview = request.url.path == DEMO_PATHS[0]
        async with self.slots:
            payload = await read_json(request, {"instruction", "mode"} if preview else {"scenario", "confirmation"})
            matrix = await run_in_threadpool(matrix_loader)
            context = _saved_context(matrix)
            try:
                if preview:
                    result = await run_in_threadpool(self.signer.preview, payload["instruction"], context, payload["mode"], self.provider)
                else:
                    scenario = self.signer.confirmed(payload["scenario"], payload["confirmation"], context)
                    result = await run_in_threadpool(run_saved_exploration, matrix, loader, scenario)
            except ScenarioError as error:
                raise scenario_http_error(error) from error
        return JSONResponse(result, headers={"Cache-Control": "no-store"})
