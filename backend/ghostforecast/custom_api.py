"""Bounded API for ephemeral, session-isolated custom analysis jobs."""

import asyncio
import hashlib
import json
import logging
import re
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, HTTPException, Request
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import ClientDisconnect
from starlette.responses import JSONResponse

from .custom_input import CONFIG_LIMITS, MAX_BODY_BYTES, MAX_CSV_BYTES, MAX_ROWS, InputError, csv_text, open_csv, validated_config
from .custom_jobs import JOB_TIMEOUT, RESULT_TTL, CapacityError, CustomJobs
from .scenario_compiler import PreviewSigner, ScenarioContext, ScenarioError, ScenarioProvider
from .scenario_http import read_json, scenario_http_error


PREFIX = "/api/v1/custom"
ORIGINS = {"http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8001", "http://127.0.0.1:8001"}
TOKEN = re.compile(r"Bearer ([A-Za-z0-9_-]{43})\Z")
LOGGER = logging.getLogger("uvicorn.error")
UPLOAD_SLOTS = 2


def _unique_object(items: list[tuple]) -> dict:
    value = dict(items)
    if len(value) != len(items):
        raise ValueError("Duplicate JSON fields")
    return value


async def _body(request: Request, fields: set[str]) -> dict:
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        raise HTTPException(415, "Send an application/json request from the custom workspace.")
    length = request.headers.get("content-length")
    if length is not None and (not length.isascii() or not length.isdecimal() or len(length) > 7 or int(length) > MAX_BODY_BYTES):
        raise HTTPException(413, "The upload request exceeds the 768 KiB limit.")
    body = bytearray()
    try:
        async with asyncio.timeout(5):
            async for part in request.stream():
                if len(body) + len(part) > MAX_BODY_BYTES:
                    raise HTTPException(413, "The upload request exceeds the 768 KiB limit.")
                body.extend(part)
    except TimeoutError as error:
        raise HTTPException(408, "The upload timed out. Retry with a local CSV file.") from error
    except ClientDisconnect as error:
        raise HTTPException(400, "The upload was interrupted.") from error
    try:
        value = json.loads(body.decode("utf-8"), object_pairs_hook=_unique_object)
    except (ValueError, RecursionError) as error:
        raise HTTPException(400, "The upload request contains invalid UTF-8 JSON.") from error
    if type(value) is not dict or set(value) != fields:
        raise HTTPException(422, "Send only the expected CSV and configuration fields.")
    return value


def _token(request: Request) -> str:
    match = TOKEN.fullmatch(request.headers.get("authorization", ""))
    if match is None:
        raise HTTPException(404, "This job is unavailable or has expired.")
    return match.group(1)


def create_app(
    jobs: CustomJobs | None = None, *, prefix: str = PREFIX, allowed_hosts: tuple[str, ...] = ("localhost", "127.0.0.1"),
    allowed_origins: set[str] | None = None, require_mutation_origin: bool = False, scenario_provider: ScenarioProvider | None = None,
) -> FastAPI:
    origins = frozenset(ORIGINS if allowed_origins is None else allowed_origins)
    signer = PreviewSigner()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.jobs = jobs if jobs is not None else CustomJobs()
        app.state.upload_slots = asyncio.Semaphore(UPLOAD_SLOTS)

        async def expire_results() -> None:
            while True:
                await asyncio.sleep(1)
                app.state.jobs.expire()

        cleanup = asyncio.create_task(expire_results())
        try:
            yield
        finally:
            cleanup.cancel()
            with suppress(asyncio.CancelledError):
                await cleanup
            await asyncio.to_thread(app.state.jobs.close)

    app = FastAPI(title="GhostForecast custom analysis", lifespan=lifespan, docs_url=None, redoc_url=None,
                  openapi_url=None, redirect_slashes=False)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts, www_redirect=False)

    @app.middleware("http")
    async def private_requests(request: Request, call_next):
        origin = request.headers.get("origin")
        mutation = request.method in ("POST", "DELETE")
        if (request.headers.get("sec-fetch-site") == "cross-site" or (origin is not None and origin not in origins)
                or (require_mutation_origin and mutation and origin not in origins)):
            response = JSONResponse({"detail": "Use the same-origin GhostForecast workspace."}, status_code=403)
        elif request.scope["query_string"]:
            response = JSONResponse({"detail": "Custom requests do not accept query parameters."}, status_code=422)
        else:
            try:
                if request.method == "POST":
                    slots = request.app.state.upload_slots
                    if slots.locked():
                        response = JSONResponse({"detail": "The upload limit is busy. Retry in a moment."}, status_code=429,
                                                headers={"Retry-After": "2"})
                    else:
                        async with slots:
                            response = await call_next(request)
                else:
                    response = await call_next(request)
            except Exception:
                # Exception details can include uploaded values. Keep this boundary body- and token-free.
                LOGGER.error("Custom analysis request failed unexpectedly.")
                response = JSONResponse({"detail": "The analysis service could not complete this request."}, status_code=500)
        response.headers.update({"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"})
        return response

    @app.get(f"{prefix}/capabilities")
    async def capabilities() -> dict:
        return {"csv_bytes": MAX_CSV_BYTES, "max_rows": MAX_ROWS, "frequency": "hourly UTC",
                "timeout_seconds": JOB_TIMEOUT, "result_ttl_seconds": RESULT_TTL, "settings": CONFIG_LIMITS}

    @app.post(f"{prefix}/columns")
    async def columns(request: Request) -> dict:
        payload = await _body(request, {"csv"})
        try:
            headers, _ = open_csv(csv_text(payload["csv"]))
        except InputError as error:
            raise HTTPException(422, str(error)) from error
        return {"columns": headers}

    @app.post(f"{prefix}/job", status_code=202)
    async def start(request: Request) -> dict:
        payload = await _body(request, {"csv", "config"})
        try:
            csv = csv_text(payload["csv"])
            config = validated_config(payload["config"])
            token = await asyncio.to_thread(request.app.state.jobs.start, csv, config)
        except InputError as error:
            raise HTTPException(422, str(error)) from error
        except CapacityError as error:
            raise HTTPException(429, str(error), headers={"Retry-After": "2"}) from error
        except OSError as error:
            raise HTTPException(503, "The analysis worker could not start.") from error
        return {"token": token}

    @app.get(f"{prefix}/job")
    def status(request: Request) -> dict:
        job = request.app.state.jobs.get(_token(request))
        if job is None:
            raise HTTPException(404, "This job is unavailable or has expired.")
        return job

    @app.delete(f"{prefix}/job")
    def discard(request: Request) -> dict:
        job = request.app.state.jobs.discard(_token(request))
        if job is None:
            raise HTTPException(404, "This job is unavailable or has expired.")
        return job

    def reference_for(request: Request) -> tuple[dict, ScenarioContext]:
        token = _token(request)
        snapshot = request.app.state.jobs.get(token)
        reference = snapshot.get("result") if snapshot and snapshot["status"] == "ready" else None
        if not reference or "analysis_id" not in reference:
            raise HTTPException(404, "The clean analysis is unavailable or expired. Run the CSV analysis again.")
        config = reference["config"]
        return reference, ScenarioContext(f"custom:{token}:{reference['analysis_id']}", config["unit"], config["horizon"], True)

    @app.post(f"{prefix}/exploration/preview")
    async def preview_scenario(request: Request) -> dict:
        payload = await read_json(request, {"instruction", "mode"})
        _, context = reference_for(request)
        try:
            return await asyncio.to_thread(signer.preview, payload["instruction"], context, payload["mode"], scenario_provider)
        except ScenarioError as error:
            raise scenario_http_error(error) from error

    @app.post(f"{prefix}/exploration/run", status_code=202)
    async def run_scenario(request: Request) -> dict:
        payload = await read_json(request, {"scenario", "confirmation", "csv"}, MAX_BODY_BYTES)
        reference, context = reference_for(request)
        try:
            scenario = signer.confirmed(payload["scenario"], payload["confirmation"], context)
            csv = None
            if scenario["kind"] == "historical_outage":
                csv = csv_text(payload["csv"])
                if hashlib.sha256(csv.encode()).hexdigest() != reference["dataset_sha256"]:
                    raise InputError("Supply the same CSV used by the clean analysis.")
            elif payload["csv"] is not None:
                raise InputError("Outcome shocks use the saved forecasts and need no CSV upload.")
            config = validated_config(reference["config"])
            # Keep only clean rows and calibration in the child-process arguments.
            clean = {**reference, "cells": [cell for cell in reference["cells"] if cell["scenario"] == "clean"]}
            clean.pop("audit", None)
            token = await asyncio.to_thread(request.app.state.jobs.start, csv, config, exploration=(clean, scenario))
        except ScenarioError as error:
            raise scenario_http_error(error) from error
        except InputError as error:
            raise HTTPException(422, str(error)) from error
        except CapacityError as error:
            raise HTTPException(429, str(error), headers={"Retry-After": "2"}) from error
        except OSError as error:
            raise HTTPException(503, "The analysis worker could not start.") from error
        return {"token": token}

    return app


app = create_app()
