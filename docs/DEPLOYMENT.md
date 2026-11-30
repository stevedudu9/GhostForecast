# Reproducible demo deployment

The production image serves the compiled React application and the existing demo API from a single origin. Starlette and Uvicorn serve the verified response files. The scientific backend and its training packages stay in the local benchmark environment. The production image contains the pinned prepared data, its EIA attribution, four clean runs, 16 outage runs, four calibration runs, and 101 API responses prepared from those records. The image validates the archive digest at build time and validates the extracted files and protocol versions at startup.

## Prepare or obtain the release bundle

From a fresh checkout, place the approved archive at `release/demo-v1.zip` and its separately verified checksum at `release/demo-v1.sha256`. This is sufficient to build a demo image. The release directory is ignored by Git.

To recreate the bundle from the frozen benchmark environment, first prepare the fixture and all three sets of records. The pinned original download is listed in the [dataset provenance](../data/demo/electricity_isne_hourly_v1.json). If EIA replaces the upstream file with a newer revision, the preparation command stops on the checksum mismatch. Use the prepared CSV in the verified release archive or obtain the exact original revision. EIA data attribution is included with the fixture. The project MIT license and third-party notices are separate from the source data attribution. [EIA reuse policy](https://www.eia.gov/about/copyrights_reuse.php)

To extract the approved bundle for an offline check, run `python -m deployment.bundle unpack release/demo-v1.zip release/verified --sha256 $env:DEMO_BUNDLE_SHA256` from the repository root. Set the expected digest before running the command. The prepared CSV and provenance are in the extracted `fixture` directory.

```powershell
New-Item -ItemType Directory -Force data/raw
curl.exe --fail --location 'https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/EIA930_BALANCE_2024_Jul_Dec.csv' --output data/raw/EIA930_BALANCE_2024_Jul_Dec.csv
.\.venv\Scripts\python.exe scripts/prepare_electricity.py
.\.venv\Scripts\python.exe scripts/prepare_electricity.py --check
.\.venv\Scripts\python.exe scripts/evaluate_model_benchmark.py
.\.venv\Scripts\python.exe scripts/evaluate_model_benchmark.py --outage none --outage recent_6h --outage recent_24h --outage weekly_reference_24h
.\.venv\Scripts\python.exe scripts/calibrate_demo.py --report
.\.venv\Scripts\python.exe -m scripts.prepare_release
```

The benchmark and calibration commands can fit missing local records and take several minutes. The packaging command requires completed artifacts and uses the existing evaluators to prepare deterministic responses without model fitting. Each member carries a SHA-256 and length in the manifest. Record identities, dependency versions, dataset provenance and statistical protocol versions are recorded. Recorded fit times and saved outage scoring times stay with their artifacts. New packaging-time or request-time timings for derived responses are omitted. Keep the archive checksum in a trusted release channel independently of the ZIP. Identical saved inputs and the same preparation environment reproduce the ZIP digest. A new fit in a different numerical environment may produce different forecasts or timing measurements. Use the approved archive to reproduce the published run.

## Build and run locally

Use a Linux Docker engine with Compose v2. The tested platform is `linux/amd64`. The build pins its Python and Node base image digests, installs the npm lockfile and checks production Python wheel hashes. The image serves only the files needed for the demo. The Compose example publishes to loopback and runs the application with a read-only filesystem, a non-root UID, dropped capabilities and no new privileges. [Docker multi-stage builds](https://docs.docker.com/build/building/multi-stage/)

```powershell
$env:DEMO_BUNDLE_SHA256 = (Get-Content release/demo-v1.sha256).Trim()
docker compose build
docker compose up -d --wait
Invoke-RestMethod http://127.0.0.1:8080/api/health
docker compose down
```

Open [the local demo](http://127.0.0.1:8080) while the container is running. Use `docker compose build --no-cache` to repeat the clean image check. The Vite and FastAPI development commands in the [README](../README.md) remain available for scientific changes.

## Hosted settings

Build the same image from the approved bundle digest. Configure a single instance, a health probe at `/api/health` and a TLS-terminating provider or reverse proxy. The image uses the provider's `PORT` if supplied. Set `GHOSTFORECAST_ALLOWED_HOSTS` to the exact public hostnames and the hostname used by the provider's health probes. The built-in Docker probe connects on loopback with the first allowed host. Set `GHOSTFORECAST_HSTS=1` once the public host serves HTTPS consistently. Set any per-client or burst rate limit at the public edge. Use the image's existing non-root user and a read-only filesystem where the provider supports it.

| Variable | Default or example |
| --- | --- |
| `DEMO_BUNDLE_SHA256` | Required build argument containing the separately verified 64-character lowercase digest |
| `PORT` | `8080` inside the image |
| `GHOSTFORECAST_BIND_HOST` | `0.0.0.0` inside the image |
| `GHOSTFORECAST_ALLOWED_HOSTS` | `localhost,127.0.0.1`. Use explicit public hostnames and omit ports |
| `GHOSTFORECAST_HSTS` | `0`. Set to `1` behind verified HTTPS |
| `GHOSTFORECAST_CONCURRENCY` | `32` connections or tasks. Accepts 4–256 |
| `GHOSTFORECAST_HOST_PORT` | Compose publishes `8080` on loopback |
| `GHOSTFORECAST_MEMORY_LIMIT`, `GHOSTFORECAST_CPUS` | Compose limits of `384m` and `1.0` |

The production server accepts GET and HEAD, rejects request bodies and URLs longer than 512 bytes, and accepts only the existing preset values. Uvicorn uses bounded concurrency, a five-second keep-alive and a 16 KiB incomplete HTTP event limit. It does not trust forwarded headers. Successful fingerprinted frontend assets are cached. HTML, the API, and error responses use `no-store`. The app sets content security, framing, referrer and other browser headers. No database, writable artifact mount, runtime credentials, or runtime package download is required.

## Low-cost hosting assessment

Budget one instance and start with at least 512 MB RAM on a managed service. A single vCPU provides headroom for serving simultaneous responses. Smaller shared-CPU plans may fit a lightly used demo. Check latency on the selected plan before publishing. Prices below were checked on 30 November 2026 and may vary by region or usage.

The verified local Linux build was 49.6 MB according to Docker. The release ZIP was 2.42 MB. The container used roughly 29 MiB according to Docker after the smoke run and reached roughly 44 MiB in the memory control group's peak counter. With limits of one CPU and 384 MiB, 60 warmed loopback requests from six concurrent clients returned a median of 54.6 ms and a 94.0 ms 95th percentile. These measurements are from the local Docker host.

| Option | Fit and trade-off |
| --- | --- |
| Render Free or Starter | Free has 512 MB and idles after 15 minutes. Starter provides 512 MB and 0.5 CPU from US$7 per month with an always-on instance. Both can host a prebuilt image. [Docker hosting](https://render.com/hosting/docker) · [Compute plans](https://render.com/docs/compute-plans) |
| Amazon Lightsail Containers | Nano is US$7 per month for 512 MB and 0.25 shared vCPU. The 1 GB Micro tier is US$10 per month. Check the selected AWS region and transfer rates. [Lightsail pricing](https://aws.amazon.com/lightsail/pricing/#Containers) |
| Fly.io shared CPU | The pricing table shows a starting example of US$3.32 per month for one shared vCPU with 512 MB while continuously running. Region, data transfer and other resources affect the bill. [Fly.io resource pricing](https://www.fly.io/docs/about/pricing/#started-fly-machines) |

## Verification

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests deployment/tests
git diff --check
```

The deployment tests verify reproducible ZIPs, fail closed on incompatible protocols and altered artifacts, check request limits and security headers, and compare all production responses against the scientific API. The parity check compares every field except ephemeral scoring times. Check Backtest, Stress Test, the Survival Matrix, and interval evidence in the container browser before publishing.
