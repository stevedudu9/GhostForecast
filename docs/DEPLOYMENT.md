# Reproducible demo deployment

The Investigator reads the verified archive and uses the read-only demo endpoints. The pinned public checkpoint predates this Investigator implementation. [Investigator guide](INVESTIGATOR.md)

The default `production` target serves compiled React, the Investigator, and the read-only demo. It omits model-fitting packages and the upload UI. The explicit `live` target additionally serves the custom workspace and its bounded analysis API on the same origin. Both targets share the verified bundle containing the prepared data, four clean runs, 16 outage runs, four calibration runs, and 101 saved API responses. The build and startup verify the archive and its protocol versions.

## Prepare or obtain the release bundle

A fresh checkout includes the verified `release/demo-v1.zip` and its checksum at `release/demo-v1.sha256`. These are the only tracked release files. The Render Blueprint pins the approved digest as a public Docker build argument. The remote build gets the archive directly from Git, with no release upload, Git LFS, external data download or benchmark fit.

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

The benchmark and calibration commands can fit missing local records and take several minutes. The packaging command requires completed artifacts and uses the existing evaluators to prepare deterministic responses without model fitting. Each member carries a SHA-256 and length in the manifest. Record identities, dependency versions, dataset provenance and statistical protocol versions are recorded. Recorded fit times and saved outage scoring times stay with their artifacts. New packaging-time or request-time timings for derived responses are omitted. Review the manifest and new archive digest before intentionally updating the tracked ZIP, checksum and Blueprint together. Identical saved inputs and the same preparation environment reproduce the ZIP digest. A fit in a different numerical environment may produce different forecasts or timing measurements. Use the approved archive to reproduce the published run.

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

## Combined production image

Use the explicit `live` target for Dataset, Backtest, Stress test, Survival matrix, Investigator and custom CSV analysis on one origin. The reference Compose profile starts a Linux container with one CPU, 512 MiB RAM, no additional swap, 64 process IDs, an init process and a read-only root. One Uvicorn process serves the requests. The job coordinator admits one isolated model worker and terminates it at the existing 45-second deadline or upon cancellation.

```powershell
$env:DEMO_BUNDLE_SHA256 = (Get-Content release/demo-v1.sha256 -Raw).Trim()
docker compose -f compose.live.yaml up --build -d --wait
```

Open [the combined app](http://127.0.0.1:8080). Under **Dataset**, **Run baseline** retrieves the saved electricity results, and **Open custom analysis** uploads to the same origin. If changing `GHOSTFORECAST_HOST_PORT`, set `GHOSTFORECAST_PUBLIC_ORIGIN` to the exact corresponding browser origin. For an approved external host, set `GHOSTFORECAST_ALLOWED_HOSTS` and an exact `https://` `GHOSTFORECAST_PUBLIC_ORIGIN` and enable `GHOSTFORECAST_HSTS=1`. The live profile expects one replica and one server process because the job capability and results are process-local. At an external ingress, use TLS, a connection/header deadline, and a bounded request rate. Keep body, authorization-header, and response capture disabled.

| Boundary | Combined production configuration |
| --- | --- |
| Routing | Only custom columns, job and capabilities endpoints are mounted. Demo routes accept body-free GET and HEAD. Upload and cancellation require the configured origin. |
| Uploads | At most two upload bodies are read concurrently. The 384 KiB CSV, 768 KiB envelope, 4,096 rows, 32 columns and five-second body-read limit still apply. |
| Workers | One active job, four temporary job slots, a 45-second deadline, single-threaded numerical libraries and a five-minute terminal-state expiry. |
| Privacy | Session capabilities only in the Authorization header. Custom responses use `no-store`. Access logging is disabled and unexpected custom errors log a fixed message. Input data and results remain in memory and have no path into the verified archive. |

Run the mixed-load and fault checks against the local read-only container. The verifier sends requests from the host so client overhead is outside the measured container. It uses synthetic data only and deliberately terminates one active test worker.

```powershell
$serviceId = docker compose -f compose.live.yaml ps -q ghostforecast
python -m scripts.verify_live_release --container $serviceId
```

### Measured release checks

The maximum live run used 4,096 hourly rows, a 24-hour horizon, 12 calibration folds and eight final folds. Three clients cycled through the electricity baseline, Survival Matrix and Investigator during that run. Memory is the Linux cgroup peak for the whole container, including the web server and worker. CPU is container CPU time during the measured interval. The elapsed time is from submission to terminal status and includes admission, worker startup and polling.

| Local Docker allocation | Live result and elapsed | CPU time | Peak RAM | Successful simultaneous demo requests | Demo median / p95 |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 CPU, 512 MiB | Completed in 4.50 s | 4.38 CPU-s | 240.70 MiB | 30 | 15 / 47 ms |
| 0.1 CPU, 512 MB | Timed out, observed after 53.80 s | 5.49 CPU-s | 162.77 MiB | 120 | 109 / 392 ms |

Neither profile recorded an out-of-memory event. Under the full profile, a six-way submission burst admitted one worker and rejected the other five. Two stalled upload bodies occupied the upload slots and timed out while the demo remained responsive. Cancellation and deliberate worker termination released the execution slot. Repeated uploads reproduced the same statistical results. A canary in synthetic uploaded data and job capabilities stayed out of container logs. The container had no writable mounts or workload filesystem changes, and the frozen baseline response hash matched before and after the load. The integration suite also compared all 101 saved responses byte for byte.

The 1 December 2026 recheck completed the same one-CPU workload in 9.06 seconds with 8.94 CPU-seconds, 267.42 MiB peak memory, and 51 successful demo requests. Demo median and p95 latency were 31 and 578 ms. The Free-equivalent recheck answered `/api/health` directly, but Docker's health probe and the verifier's first baseline request timed out before a live job could be submitted.

Render Free's published allocation is 0.1 CPU and 512 MB. Keep `render.yaml` on the default demo-only target. Two earlier CPU-limited runs reached the live worker deadline. The combined build is verified for the tested one-CPU Docker profile. Future external hosting needs approval and verification of sustained CPU capacity, ingress limits and logging policy. [Render compute plans](https://render.com/docs/compute-plans) · [Render Free behavior](https://render.com/docs/free)

### Demo-only rollback

Stop the combined service before reusing its local port. The existing Compose file builds the default `production` target, which excludes the custom routes, UI and fitting packages. Both versions use the same pinned release archive.

```powershell
docker compose -f compose.live.yaml down
docker compose -f compose.yaml up --build -d --wait
Invoke-RestMethod http://127.0.0.1:8080/api/health
```

For a future authorized Render rollback, open the service's **Deploys** page, find the last verified demo deploy, and choose **Rollback**. The currently published demo checkpoint is `9beb7ce`. The local `d9a1b7b` checkpoint also builds the demo-only image and includes the Investigator. If the old build artifact has expired, manually deploy the verified commit using the default Docker target. Verify the health endpoint and a saved benchmark response after the rollback. [Render rollbacks](https://render.com/docs/rollbacks)

## Deploy on Render Free

1. **Publish the reviewed branch.** In GitHub, create an empty public repository under the account or organization that will own GhostForecast. Leave the GitHub README, license and ignore-file initialization options off because the local repository already contains these. From the GhostForecast root, verify the two release files are tracked, replace `OWNER` below with the intended GitHub owner, and push `main` once publication is approved. Use GitHub authentication through your existing credential manager or browser. [GitHub instructions for publishing existing local code](https://docs.github.com/en/migrations/importing-source-code/using-the-command-line-to-import-source-code/adding-locally-hosted-code-to-github)

   ```powershell
   git status --short
   git ls-files --error-unmatch release/demo-v1.zip release/demo-v1.sha256
   git log -1 --oneline
   git remote add origin https://github.com/OWNER/GhostForecast.git
   git push -u origin main
   ```

2. **Open a Blueprint.** In the Render Dashboard, connect GitHub and grant access to the GhostForecast repository. Select **New → Blueprint**, pick the repository and `main`, and use the root `render.yaml`. Review the preview before applying it. It should show one new Docker web service named `ghostforecast-demo` on **Free**, with no database, disk, or paid resource. If that service name identifies an existing service in the workspace, give the new demo a distinct name before applying. Review included build and bandwidth usage. For a zero-spend setup, use a workspace without a payment method so Render stops or suspends usage when applicable limits are reached. [Blueprint settings](https://render.com/docs/blueprint-spec) · [Free usage limits](https://render.com/docs/free)

3. **Deploy the selected commit.** Apply the Blueprint only after confirming the Free preview. Render passes `DEMO_BUNDLE_SHA256` from the Blueprint to Docker as a build argument. Expect the build log to report 24 verified records and 101 API responses. The service listens on `0.0.0.0:10000` and passes the HTTP probe at `/api/health`. The app adds the exact platform-provided `RENDER_EXTERNAL_HOSTNAME` to its host allowlist. Auto-deploy is off. To release an updated verified commit later, deploy it explicitly from the service's dashboard and sync any changed Blueprint settings. [Docker build variables](https://render.com/docs/docker#environment-variable-translation) · [Render default environment variables](https://render.com/docs/environment-variables) · [HTTP health checks](https://render.com/docs/health-checks)

4. **Verify the public demo.** Use the HTTPS hostname shown by Render. Open `/api/health` and confirm `{"status":"ok"}`. Open Dataset, choose **Run baseline**, then inspect Backtest, a stress scenario, the Survival Matrix, and an interval detail. Render Free can sleep after 15 minutes without inbound traffic, and the first request after sleep can take about a minute. Treat the Free service as a public demo and verify the warm app before a live walkthrough. [Render Free behavior](https://render.com/docs/free)

### Public demo scope

The hosted app replays saved forecasts and scores for one pinned EIA dataset. **Run baseline** and **Run stress test** retrieve precomputed records from the image. Custom analysis is available in the local development service and the opt-in combined container. The Render Blueprint selects the default demo-only Docker target.

## Hosted settings

Build the same image from the approved bundle digest. Configure a single instance, a health probe at `/api/health` and a TLS-terminating provider or reverse proxy. The image uses the provider's `PORT` if supplied. Set `GHOSTFORECAST_ALLOWED_HOSTS` to the exact public hostnames and the hostname used by the provider's health probes. The built-in Docker probe connects on loopback with the first allowed host. Set `GHOSTFORECAST_HSTS=1` once the public host serves HTTPS consistently. Set any per-client or burst rate limit at the public edge. Use the image's existing non-root user and a read-only filesystem where the provider supports it.

| Variable | Default or example |
| --- | --- |
| `DEMO_BUNDLE_SHA256` | Required build argument containing the separately verified 64-character lowercase digest |
| `PORT` | `8080` inside the image |
| `GHOSTFORECAST_BIND_HOST` | `0.0.0.0` inside the image |
| `GHOSTFORECAST_ALLOWED_HOSTS` | `localhost,127.0.0.1`. Use explicit public hostnames and omit ports |
| `RENDER_EXTERNAL_HOSTNAME` | Supplied by Render and added as a single allowed hostname |
| `GHOSTFORECAST_HSTS` | `0`. Set to `1` behind verified HTTPS |
| `GHOSTFORECAST_CONCURRENCY` | `32` connections or tasks. Accepts 4–256 |
| `GHOSTFORECAST_HOST_PORT` | Compose publishes `8080` on loopback |
| `GHOSTFORECAST_MEMORY_LIMIT`, `GHOSTFORECAST_CPUS` | Compose limits of `384m` and `1.0` |

The stored benchmark routes accept GET and HEAD and accept only the existing preset values. The demo-only server also accepts same-origin POST for the two scenario endpoints. Each scenario request is capped at 4 KiB, and scoring runs against the verified archive without model-fitting packages. The live profile additionally supports exploratory outage refits with the existing custom job limits. The URL limit is 512 bytes. Both targets use Uvicorn with bounded concurrency, a five-second keep-alive and a 16 KiB incomplete HTTP event limit, and ignore forwarded headers. Successful fingerprinted assets are cached. HTML, API responses and errors use `no-store`. Both targets set content security, framing and referrer headers. Neither launch path requires a database, writable artifact mount, runtime credentials, or package downloads. [Scenario endpoint details](SCENARIO_EXPLORER.md)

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
