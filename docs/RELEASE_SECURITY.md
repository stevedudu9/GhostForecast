# Release security review

The 1 December Debian 13 scan reported 53 high-severity package findings per image, representing 13 distinct advisories across 21 binary packages. A final 2 December Trivy 0.76.2 scan again reported zero critical and 53 high-severity package findings per image. It classified 46 as affected and seven as fix deferred, with no Debian fixed version listed. One advisory can apply to several packages built from the same source.

| Package family | Prior findings | Runtime exposure |
| --- | ---: | --- |
| util-linux family | 36 | Includes mount and login utilities and the shared blkid, mount, UUID, smartcols and lastlog libraries. GhostForecast’s request paths do not run these utilities or perform mounts or login. The image runs as UID 65532. Compose also drops capabilities and makes the root read-only. |
| OpenSSL | 6 | Python’s `_ssl` extension links to the installed OpenSSL libraries. The published design terminates HTTPS at Render and uses cleartext HTTP to Uvicorn. The saved search has no TLS client or provider calls. The linked libraries remain present. |
| SQLite | 3 | Python ships a dynamically linked `_sqlite3` extension. The production service reads verified JSON and keeps search results in memory. Neither profile opens a SQLite database on its request path. |
| ncurses, libacl, systemd/udev and Perl | 8 | These are terminal, access-control, device-service and runtime support packages. The application does not expose a terminal, Perl interpreter, system service manager or device controls. Package presence still counts in the image scan. |

The current Debian security repository offered upgrades for `passwd` and `login.defs`. Neither update is associated with a fixed version for a finding in the outstanding high-severity set. The runtime already includes the pinned `libzstd1` security update. Review the outstanding package findings before external deployment. [Debian Security Tracker](https://security-tracker.debian.org/tracker/)

## Compatible runtime options

| Option | Compatibility and security trade-off |
| --- | --- |
| Official Python 3.12 slim on Debian 13 | Verified for both profiles. It retains the existing Python lock and the glibc-based live-model wheels. It remains the lowest-change release target. |
| Official Python 3.12 slim on Debian 12 | ABI-compatible and previously built successfully. The pinned rollback-era image reported 100 high and two critical package findings. Returning to it increases the measured advisory count. |
| Ubuntu 24.04 with system Python 3.12 | A plausible glibc-compatible option. It uses Ubuntu’s patched Python package and would need a pinned OS package set, a rebuilt virtual environment, both profile tests, and a fresh image scan before adoption. [Ubuntu Python 3.12 packages](https://packages.ubuntu.com/noble/python3.12) |
| Alpine or stock Debian 13 distroless Python | Alpine uses musl and cannot directly reuse the installed manylinux LightGBM wheel. The stock Debian 13 distroless Python image provides Python 3.13 and would require a new interpreter lock or separately assembled runtime. [Official Python container variants](https://hub.docker.com/_/python) · [Distroless Python compatibility](https://github.com/GoogleContainerTools/distroless/blob/main/python3/README.md) |

The exposure review is based on installed linkage and the application’s request paths. The findings remain tracked at the package level.

Gitleaks found no secrets in Git history or the release changes. npm audit and pip-audit reported no known vulnerabilities in the checked frontend and production Python dependencies.

## Chronos feature branch

The pinned offline stack produced 11 PyPI audit entries across eight unique advisories in Transformers 4.57.6 and PyTorch 2.10.0. Several concern loading untrusted models, checkpoints, tokenizer or generation files, and one concerns TorchScript. These packages and the weight file are absent from both candidate production images. The optional offline evaluator accepts only the exact hash-verified Amazon config and safetensors, loads locally with remote code disabled, and has no CSV or public model-loading endpoint. Keep that dedicated environment offline during preparation and use trusted local files. The audit still applies to other uses of the pinned packages. Upgrading either dependency requires a new reproducibility check against the frozen recorded forecasts. [Pinned source and offline setup](CHRONOS.md)

Candidate scans on 2 December found zero known npm or production Python dependency advisories and no Gitleaks findings. Trivy reported zero critical and 53 high-severity package findings per Debian image, with 13 unique advisories and no fixed Debian package versions listed. The runtime exposure and mitigation review above still applies.
