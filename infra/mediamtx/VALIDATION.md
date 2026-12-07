# SRS and MediaMTX validation register

This report distinguishes static configuration checks from runtime evidence.
No runtime result is marked passed without a live publisher, SRS, MediaMTX,
and player test.

## Static validation

| ID | Check | Result | Evidence |
| --- | --- | --- | --- |
| S-01 | Development Compose merge | PASS | `docker compose --env-file deploy\dev\.env.example -f compose.yaml -f compose.dev.yaml config --quiet` exited 0. |
| S-02 | Staging Compose merge | PASS | `docker compose --env-file deploy\staging\.env.example -f compose.yaml -f compose.staging.yaml config --quiet` exited 0. |
| S-03 | Production Compose merge | PASS | `docker compose --env-file deploy\production\.env.example -f compose.yaml -f compose.prod.yaml config --quiet` exited 0. |
| S-04 | YAML syntax | PASS | PyYAML 6.0.3 parsed all 7 `*.yaml` and `*.yml` files. This is syntax validation, not the MediaMTX/SRS runtime parser. |
| S-05 | Pinned MediaMTX schema and forwarding directives | SOURCE REVIEW PASS | Compared the RTSP/RTSPS, authentication, `pathDefaults.forward`, and RTMP destination syntax with the official v1.20.0 configuration, forwarding documentation, and source tests linked in [README.md](README.md). Runtime config parsing remains unverified. |
| S-06 | SRS v7.0-b0 directives | SOURCE REVIEW PASS | Compared RTMPS, HTTPS API/HTTP server, SRT, RTC, and HLS directive shapes with tagged upstream configuration examples. Runtime config parsing remains unverified. |
| S-07 | TLS key/cert file scan and ignore rules | STATIC PASS | `git check-ignore -v` confirmed generated `*.key`, `*.crt`, and `*.pem` files are ignored; a tracked-file and private-key/token-pattern scan found no actual credentials or generated certificates. |
| S-08 | GitHub Actions workflow lint | PARTIAL | Both deployment `run` scripts pass `bash -n` using Git for Windows Bash. `actionlint` is not installed; YAML syntax was checked by S-04. |
| S-09 | Environment project-name enforcement | PASS | Removing `COMPOSE_PROJECT_NAME` makes each dev, staging, and production Compose configuration fail with an environment-specific error. |
| S-10 | Deployment topology and readiness config | PASS | Merged Compose exposes MediaMTX only on TCP 8554/8322, keeps SRS RTMP available on the private network, and makes MediaMTX depend on SRS health. Multiple `--env-file` inputs validate with the installed Compose CLI. |

## Required end-to-end test register

| ID | Required test | Result | Evidence / blocker |
| --- | --- | --- | --- |
| A | RTSP publisher → MediaMTX → RTMP → SRS | BLOCKED | Docker CLI is installed, but `docker info` cannot connect to the Docker Desktop Linux engine named pipe. No pipeline was started. |
| B | RTSPS publisher → MediaMTX → RTMP → SRS | BLOCKED | Same Docker daemon limitation as A; no local certificate could be generated because OpenSSL is not installed. |
| C | HLS playback in external Base Player | BLOCKED | No runtime stack or external Base Player is available in this workspace. |
| D | WHEP playback and WebRTC media/ICE connectivity in external Base Player | BLOCKED | No runtime stack or external Base Player; no reachable deployment host/candidate is configured. |
| E | Canonical MPL-LAB-001 H.264 + AAC-LC input and forwarded codec inspection | BLOCKED | The canonical fixture is not present in the repository; Docker is unavailable. No codec compatibility is inferred. |
| F | Canonical MPL-LAB-001 H.264 + Opus input and forwarded codec inspection | BLOCKED | The canonical fixture is not present in the repository; Docker is unavailable. No codec compatibility is inferred. |
| G | Publisher disconnect/reconnect forwarding recovery | BLOCKED | Requires a running gateway and publisher; Docker is unavailable. |
| H | Multiple independent paths and stream isolation | BLOCKED | Requires live publishers and SRS observation; Docker is unavailable. |
| I | TLS certificate chain, hostname, and RTSPS handshake validation | BLOCKED | No certificates were generated and OpenSSL is unavailable. |
| J | Direct RTMP → SRS baseline versus RTSP/RTSPS gateway routes | BLOCKED | Requires live streams and comparable playback; Docker is unavailable. |

## Measurements

No values or acceptance thresholds are invented. The required measurements
remain pending runtime tests:

| Measurement | Result |
| --- | --- |
| Stream startup time | Not measured |
| Glass-to-glass latency | Not measured |
| Audio/video synchronization | Not measured |
| Frame continuity | Not measured |
| Audio continuity | Not measured |
| Playback buffering | Not measured |
| Publisher reconnect recovery time | Not measured |
| SRS and MediaMTX CPU/memory consumption | Not measured |
| HLS tmpfs mount type and generated-segment location | Not verified inside a container |

Run A-J with the canonical fixtures and an external Base Player before
claiming the end-to-end architecture is validated. Compare input and SRS
output codecs using `ffprobe`; use FFmpeg only to publish the fixtures, not
as a relay. Do not replace or rewrite the canonical fixtures. Capture actual
logs, codec reports, timings, and playback observations in this register
after the Docker runtime and test assets are available.
