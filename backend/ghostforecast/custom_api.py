"""Loopback-only API for ephemeral custom jobs, separate from the hosted demo."""

import asyncio
import json
import re
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, HTTPException, Request
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import ClientDisconnect
from starlette.responses import JSONResponse

from .custom_input import CONFIG_LIMITS, MAX_BODY_BYTES, MAX_CSV_BYTES, MAX_ROWS, InputError, csv_text, open_csv, validated_config
from .custom_jobs import JOB_TIMEOUT, RESULT_TTL, CapacityError, CustomJobs


PREFIX = "/api/v1/custom"
ORIGINS = {"http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8001", "http://127.0.0.1:8001"}
TOKEN = re.compile(r"Bearer ([A-Za-z0-9_-]{43})\Z")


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


def create_app(jobs: CustomJobs | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.jobs = jobs if jobs is not None else CustomJobs()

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

    app = FastAPI(title="GhostForecast local custom analysis", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"], www_redirect=False)

    @app.middleware("http")
    async def local_requests(request: Request, call_next):
        origin = request.headers.get("origin")
        if (origin is not None and origin not in ORIGINS) or request.headers.get("sec-fetch-site") == "cross-site":
            response = JSONResponse({"detail": "Use the local GhostForecast workspace."}, status_code=403)
        else:
            response = await call_next(request)
        response.headers.update({"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"})
        return response

    @app.get(f"{PREFIX}/capabilities")
    async def capabilities() -> dict:
        return {"csv_bytes": MAX_CSV_BYTES, "max_rows": MAX_ROWS, "frequency": "hourly UTC",
                "timeout_seconds": JOB_TIMEOUT, "result_ttl_seconds": RESULT_TTL, "settings": CONFIG_LIMITS}

    @app.post(f"{PREFIX}/columns")
    async def columns(request: Request) -> dict:
        payload = await _body(request, {"csv"})
        try:
            headers, _ = open_csv(csv_text(payload["csv"]))
        except InputError as error:
            raise HTTPException(422, str(error)) from error
        return {"columns": headers}

    @app.post(f"{PREFIX}/job", status_code=202)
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
            raise HTTPException(503, "The local analysis worker could not start.") from error
        return {"token": token}

    @app.get(f"{PREFIX}/job")
    def status(request: Request) -> dict:
        job = request.app.state.jobs.get(_token(request))
        if job is None:
            raise HTTPException(404, "This job is unavailable or has expired.")
        return job

    @app.delete(f"{PREFIX}/job")
    def discard(request: Request) -> dict:
        job = request.app.state.jobs.discard(_token(request))
        if job is None:
            raise HTTPException(404, "This job is unavailable or has expired.")
        return job

    return app


app = create_app()
