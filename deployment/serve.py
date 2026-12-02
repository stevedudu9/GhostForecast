"""Serve the verified public demo with one production ASGI process."""

import logging
import os
import re
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from pathlib import Path

import uvicorn
from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from ghostforecast.investigator import PATH, ExplanationProvider, InvalidInvestigation, investigate, parse_investigation
from ghostforecast.scenario_compiler import ScenarioProvider
from ghostforecast.scenario_http import DEMO_PATHS, SavedScenarioAPI
from ghostforecast.vulnerability_http import PATH as VULNERABILITY_SEARCH_PATH, SavedVulnerabilityAPI, archived_models
from .bundle import MODELS, SCENARIOS, BundleError, parse_object, response_name, routes, verify_directory

LOGGER = logging.getLogger("uvicorn.error")
API_ROUTES = routes()
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; worker-src 'self' blob:; "
        "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
    ),
}
METHODS = ["GET", "HEAD"]
CUSTOM_PREFIX = "/api/v1/custom"
CUSTOM_ROUTES = {
    f"{CUSTOM_PREFIX}/capabilities": ["GET"],
    f"{CUSTOM_PREFIX}/columns": ["POST"],
    f"{CUSTOM_PREFIX}/job": ["GET", "POST", "DELETE"],
    f"{CUSTOM_PREFIX}/exploration/preview": ["POST"],
    f"{CUSTOM_PREFIX}/exploration/run": ["POST"],
}


@dataclass(frozen=True)
class Settings:
    bundle: Path
    static: Path
    allowed_hosts: tuple[str, ...] = ("localhost", "127.0.0.1")
    hsts: bool = False


def error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"detail": {"code": code, "message": message}}, status_code=status)


def create_app(
    settings: Settings, *, investigator_provider: ExplanationProvider | None = None, custom_app: Starlette | None = None,
    scenario_provider: ScenarioProvider | None = None,
) -> Starlette:
    if not settings.allowed_hosts or any("*" in host or "/" in host or ":" in host for host in settings.allowed_hosts):
        raise ValueError("Set GHOSTFORECAST_ALLOWED_HOSTS to an explicit comma-separated list of hostnames without ports.")
    scenarios = SavedScenarioAPI(provider=scenario_provider, production=True, https=settings.hsts)
    vulnerability = SavedVulnerabilityAPI(https=settings.hsts)

    @asynccontextmanager
    async def lifespan(app):
        manifest = verify_directory(settings.bundle)
        if not (settings.static / "index.html").is_file():
            raise BundleError("The compiled frontend index is missing.")
        LOGGER.info("Verified demo fixture %s and %s benchmark records", manifest["dataset_sha256"], len(manifest["records"]))
        app.state.investigator_matrix = read_saved("/api/v1/demo/survival")
        app.state.vulnerability_models = archived_models(read_saved, app.state.investigator_matrix["expected_score_count"])
        async with AsyncExitStack() as stack:
            if custom_app is not None:
                await stack.enter_async_context(custom_app.router.lifespan_context(custom_app))
            yield

    def read_saved(path: str) -> dict:
        return parse_object((settings.bundle / response_name(path)).read_bytes(), path)

    async def health(request: Request):
        return JSONResponse({"status": "ok"})

    async def explore(request: Request):
        try:
            return await scenarios.handle(request, lambda: request.app.state.investigator_matrix, read_saved)
        except HTTPException as exc:
            return error(exc.status_code, "SCENARIO_REQUEST", exc.detail)

    async def vulnerability_search(request: Request):
        try:
            if request.method in METHODS:
                return vulnerability.get(request)
            return await vulnerability.post(request, request.app.state.vulnerability_models)
        except HTTPException as exc:
            response = error(exc.status_code, "VULNERABILITY_REQUEST", exc.detail)
            response.headers.update(exc.headers or {})
            return response

    def investigator(request: Request):
        try:
            query = parse_investigation(request.query_params.multi_items(), MODELS, SCENARIOS)
        except InvalidInvestigation as exc:
            return error(422, "INVALID_INVESTIGATION", str(exc))

        def load_cell(model: str, scenario: str) -> dict:
            try:
                return read_saved(f"/api/v1/demo/survival/{model}/{scenario}")
            except (OSError, BundleError):
                return {}

        return JSONResponse(investigate(
            request.app.state.investigator_matrix, load_cell, query, investigator_provider,
            vulnerability_result=vulnerability.cache.get(query.search_id),
        ))

    async def demo(request: Request):
        path = request.url.path
        if path not in API_ROUTES:
            return error(404, "ROUTE_NOT_FOUND", "This demo route does not exist.")
        constraint = API_ROUTES[path]
        pairs = request.query_params.multi_items()
        query = ""
        if constraint is not None:
            name, values = constraint
            if len(pairs) != 1 or pairs[0][0] != name or pairs[0][1] not in values:
                return error(422, "INVALID_PRESET", "Choose one of the frozen benchmark presets.")
            query = f"{name}={pairs[0][1]}"
        elif pairs:
            return error(422, "UNEXPECTED_QUERY", "This demo route takes no query parameters.")

        payload = settings.bundle / response_name(path, query)
        if not payload.is_file():
            LOGGER.error("A verified demo response is missing at runtime")
            return error(503, "DEMO_UNAVAILABLE", "This saved demo result is unavailable.")
        return FileResponse(payload, media_type="application/json")

    async def unavailable(request: Request, exc: Exception):
        LOGGER.error("Unexpected production request failure", exc_info=exc)
        response = error(500, "DEMO_ERROR", "The demo could not serve this request.")
        response.headers.update(SECURITY_HEADERS)
        response.headers["Cache-Control"] = "no-store"
        return response

    app = Starlette(
        routes=[
            Route("/api/health", health, methods=METHODS),
            Route(PATH, investigator, methods=METHODS),
            *(Route(path, explore, methods=["POST"]) for path in DEMO_PATHS),
            Route(VULNERABILITY_SEARCH_PATH, vulnerability_search, methods=[*METHODS, "POST"]),
            *([Mount(CUSTOM_PREFIX, app=custom_app)] if custom_app is not None else []),
            Route("/api", demo, methods=METHODS),
            Route("/api/{remaining:path}", demo, methods=METHODS),
            Mount("/", app=StaticFiles(directory=settings.static, html=True, check_dir=False, follow_symlink=False)),
        ],
        middleware=[
            Middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts, www_redirect=False),
            Middleware(GZipMiddleware, minimum_size=1024, compresslevel=3),
        ],
        lifespan=lifespan,
        exception_handlers={Exception: unavailable},
    )

    async def request_policy(request, call_next):
        raw_path = request.scope.get("raw_path", b"")
        query = request.scope["query_string"]
        body_size = request.headers.get("content-length", "0")
        methods = ["POST"] if request.url.path in DEMO_PATHS else CUSTOM_ROUTES.get(request.url.path, METHODS) if custom_app is not None else METHODS
        if request.url.path == VULNERABILITY_SEARCH_PATH:
            methods = [*METHODS, "POST"]
        if request.method not in methods:
            message = "The demo accepts GET and HEAD." if methods is METHODS else "This custom endpoint does not accept that method."
            response = error(405, "METHOD_NOT_ALLOWED", message)
            response.headers["Allow"] = ", ".join(methods)
        elif len(raw_path) + len(query) > 512:
            response = error(414, "REQUEST_TARGET_TOO_LONG", "The demo request URL is too long.")
        elif request.method != "POST" and (request.headers.get("transfer-encoding") or body_size != "0"):
            response = error(413, "REQUEST_BODY_NOT_ALLOWED", "The demo accepts requests without a body.")
        else:
            response = await call_next(request)

        response.headers.update(SECURITY_HEADERS)
        if settings.hsts:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        if response.status_code in (200, 206, 304) and request.url.path.startswith("/assets/"):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        else:
            response.headers["Cache-Control"] = "no-store"
        return response

    app.add_middleware(BaseHTTPMiddleware, dispatch=request_policy)
    return app


def bounded_int(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        result = int(os.environ.get(name, default))
    except ValueError as exc:
        raise SystemExit(f"{name} must be an integer between {minimum} and {maximum}.") from exc
    if not minimum <= result <= maximum:
        raise SystemExit(f"{name} must be between {minimum} and {maximum}.")
    return result


def configured_hosts() -> tuple[str, ...]:
    hosts = [name.strip() for name in os.environ.get(
        "GHOSTFORECAST_ALLOWED_HOSTS", "localhost,127.0.0.1",
    ).split(",") if name.strip()]
    render_host = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "").strip()
    if render_host:
        if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.onrender\.com", render_host):
            raise ValueError("RENDER_EXTERNAL_HOSTNAME must be the assigned onrender.com hostname.")
        hosts.append(render_host)
    return tuple(dict.fromkeys(hosts))


def configured_settings() -> Settings:
    return Settings(
        bundle=Path(os.environ.get("GHOSTFORECAST_BUNDLE_DIR", "/app/bundle")),
        static=Path(os.environ.get("GHOSTFORECAST_STATIC_DIR", "/app/static")),
        allowed_hosts=configured_hosts(),
        hsts=os.environ.get("GHOSTFORECAST_HSTS") == "1",
    )


def run_server(app: Starlette) -> None:
    uvicorn.run(
        app,
        host=os.environ.get("GHOSTFORECAST_BIND_HOST", "0.0.0.0"),
        port=bounded_int("PORT", 8080, 1, 65535),
        limit_concurrency=bounded_int("GHOSTFORECAST_CONCURRENCY", 32, 4, 256),
        timeout_keep_alive=5,
        timeout_graceful_shutdown=10,
        backlog=128,
        h11_max_incomplete_event_size=16 * 1024,
        proxy_headers=False,
        server_header=False,
        access_log=False,
        http="h11",
        ws="none",
    )


def main() -> None:
    run_server(create_app(configured_settings()))


if __name__ == "__main__":
    main()
