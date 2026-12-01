"""Opt-in production entry point for the combined demo and analysis service."""

import os
from urllib.parse import urlsplit

from fastapi.middleware.cors import CORSMiddleware
from starlette.routing import Route

from ghostforecast.api import app as fastapi_app
from ghostforecast.custom_api import create_app as create_custom_app
from ghostforecast.custom_jobs import CustomJobs
from ghostforecast.scenario_compiler import ScenarioProvider

from .serve import Settings, VULNERABILITY_SEARCH_PATH, bounded_int, configured_settings, create_app, run_server


def validate_origin(origin: str, hosts: tuple[str, ...]) -> str:
    try:
        parsed = urlsplit(origin)
        host, port = parsed.hostname, parsed.port
    except ValueError as error:
        raise ValueError("Set GHOSTFORECAST_PUBLIC_ORIGIN to an allowed HTTPS origin or local loopback URL.") from error
    loopback = host in ("localhost", "127.0.0.1")
    expected = f"{parsed.scheme}://{host}{':' + str(port) if port is not None else ''}"
    if (origin != expected or host not in hosts or parsed.scheme not in ("http", "https")
            or (parsed.scheme != "https" and not loopback) or port == 0
            or (parsed.scheme == "http" and port == 80) or (parsed.scheme == "https" and port == 443)):
        raise ValueError("Set GHOSTFORECAST_PUBLIC_ORIGIN to an allowed HTTPS origin or local loopback URL.")
    return origin


def create_live_app(settings: Settings, origin: str, *, jobs: CustomJobs | None = None,
                    scenario_provider: ScenarioProvider | None = None):
    origin = validate_origin(origin, settings.allowed_hosts)
    custom = create_custom_app(jobs, prefix="", allowed_hosts=settings.allowed_hosts, allowed_origins={origin},
                               require_mutation_origin=True, scenario_provider=scenario_provider)
    starlette_app = create_app(settings, custom_app=custom, scenario_provider=scenario_provider)

    # Mount the vulnerability search POST endpoint from the FastAPI app.
    # This replaces the demo-only 503 stub with the live scoring handler.
    async def vulnerability_search_live(request):
        scope = dict(request.scope)
        scope["path"] = VULNERABILITY_SEARCH_PATH
        scope["app"] = fastapi_app
        response_holder = {}
        async def receive():
            return await request.receive()
        async def send(message):
            if message["type"] == "http.response.start":
                response_holder["status"] = message["status"]
                response_holder["headers"] = message.get("headers", [])
            elif message["type"] == "http.response.body":
                response_holder["body"] = message.get("body", b"")
        await fastapi_app(scope, receive, send)
        from starlette.responses import Response
        return Response(
            content=response_holder.get("body", b""),
            status_code=response_holder.get("status", 500),
            headers=dict(response_holder.get("headers", [])),
        )

    # Register live vulnerability route by patching the router before returning.
    # Find and replace the stub route in the starlette app's router.
    for i, route in enumerate(starlette_app.routes):
        if hasattr(route, "path") and route.path == VULNERABILITY_SEARCH_PATH:
            from starlette.routing import Route
            starlette_app.routes[i] = Route(
                VULNERABILITY_SEARCH_PATH, vulnerability_search_live, methods=["POST"],
            )
            break

    return starlette_app


def main() -> None:
    settings = configured_settings()
    origin = os.environ.get("GHOSTFORECAST_PUBLIC_ORIGIN", f"http://127.0.0.1:{bounded_int('PORT', 8080, 1, 65535)}")
    run_server(create_live_app(settings, origin))


if __name__ == "__main__":
    main()
