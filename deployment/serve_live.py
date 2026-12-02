"""Opt-in production entry point for the combined demo and analysis service."""

import os
from urllib.parse import urlsplit

from ghostforecast.custom_api import create_app as create_custom_app
from ghostforecast.custom_jobs import CustomJobs
from ghostforecast.scenario_compiler import ScenarioProvider

from .serve import Settings, bounded_int, configured_settings, create_app, run_server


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
    return create_app(settings, custom_app=custom, scenario_provider=scenario_provider)


def main() -> None:
    settings = configured_settings()
    origin = os.environ.get("GHOSTFORECAST_PUBLIC_ORIGIN", f"http://127.0.0.1:{bounded_int('PORT', 8080, 1, 65535)}")
    run_server(create_live_app(settings, origin))


if __name__ == "__main__":
    main()
