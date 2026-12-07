# SRS and MediaMTX validation register

This report distinguishes static configuration checks from runtime evidence.
Ingestion, output availability, and playback results are reported separately
according to the evidence collected for each test.

## Static validation

| ID | Check | Result | Evidence |
| --- | --- | --- | --- |
| S-01 | Development Compose merge | PASS | `docker compose --env-file deploy\dev\.env.example -f compose.yaml -f compose.dev.yaml config --quiet` exited 0. |
| S-02 | Staging Compose merge | PASS | `docker compose --env-file deploy\staging\.env.example -f compose.yaml -f compose.staging.yaml config --quiet` exited 0. |
| S-03 | Production Compose merge | PASS | `docker compose --env-file deploy\production\.env.example -f compose.yaml -f compose.prod.yaml config --quiet` exited 0. |
| S-04 | YAML syntax | PASS | PyYAML 6.0.3 parsed all 7 `*.yaml` and `*.yml` files. This is syntax validation, not the MediaMTX/SRS runtime parser. |
| S-05 | Pinned MediaMTX schema and forwarding directives | PASS | Source-reviewed the RTSP/RTSPS, authentication, `pathDefaults.forward`, and RTMP destination syntax against official v1.20.0 references linked in [README.md](README.md). The v1.20.0 container logged `configuration loaded from /mediamtx.yml`; RTSP and RTSPS publishing/forwarding were exercised in A and B. |
| S-06 | SRS v7.0-b0 directives | PASS | Source-reviewed RTMPS, HTTPS API/HTTP server, SRT, RTC, and HLS directive shapes against tagged upstream examples. The container started with the configured file and its RTMP healthcheck passed; HLS output was verified in A, B, and E. |
| S-07 | TLS key/cert file scan and ignore rules | STATIC PASS | `git check-ignore -v` confirmed generated `*.key`, `*.crt`, and `*.pem` files are ignored; a tracked-file and private-key/token-pattern scan found no actual credentials or generated certificates. |
| S-08 | GitHub Actions workflow lint | PARTIAL | Both deployment `run` scripts pass `bash -n` using Git for Windows Bash. `actionlint` is not installed; YAML syntax was checked by S-04. |
| S-09 | Environment project-name enforcement | PASS | Removing `COMPOSE_PROJECT_NAME` makes each dev, staging, and production Compose configuration fail with an environment-specific error. |
| S-10 | Deployment topology and readiness config | PASS | Merged Compose exposes MediaMTX only on TCP 8554/8322, keeps SRS RTMP available on the private network, and makes MediaMTX depend on SRS health. Multiple `--env-file` inputs validate with the installed Compose CLI. |

## Runtime environment

- Docker Engine 29.9.1 and Docker Compose 5.6.0 were available.
- OpenSSL 3.5.9 from Git for Windows was used because `openssl` was not on
  the default PATH.
- The development stack used the pinned SRS `v7.0-b0` and MediaMTX `1.20.0`
  images. SRS became healthy; MediaMTX remained running (the image has no
  healthcheck utility).
- Development host ports were bound to `127.0.0.1`. MediaMTX exposed TCP
  8554/8322; SRS RTMP, APIs, HTTP/HLS, and playback ports were also loopback
  bound. MediaMTX forwarded to `rtmp://srs:1935/...` over the private Compose
  network.
- Runtime inspection confirmed SRS's 2 GiB memory limit and 512 MiB HLS
  tmpfs at `/dev/shm/srs-hls`, plus MediaMTX's 512 MiB memory limit.
- Both containers dropped all Linux capabilities and set
  `no-new-privileges`; configuration and certificate mounts were read-only.
  Compose does not override either image's default user, so this run does not
  establish non-root execution.
- The deployment workflow uses
  `docker compose up -d --wait --wait-timeout 60`, grants only
  `contents: read`, and uses strict SSH host
  verification with the configured known-hosts secret. The pinned images
  are Docker Hub images; no GHCR authentication is used. SRS reached its
  Compose healthcheck. MediaMTX has no healthcheck, so Compose's wait covers
  its running state; the RTSP/RTSPS protocol paths were separately exercised
  in this local development run. No remote deployment was performed.
- The local development certificate and key matched. The certificate SANs
  were `localhost` and `127.0.0.1`, and validity was Dec 7, 2026 through
  Dec 7, 2027. A TLS 1.3 RTSPS handshake and RTSP OPTIONS request succeeded.
  The generated files remain ignored and are not staged or committed.
- Canonical fixtures were read from the existing
  `D:\OpalLive\MediaPipelineLayer\media\fixtures` directory and were not
  copied or modified. Their recorded SHA-256 values matched the fixture
  metadata:
  - H.264 + AAC-LC `source.mkv`:
    `12a1e8f5c8f567df3c5a8fc0e866d1a31b6e1868ea9f942732473403d5524ee8`
  - H.264 + Opus `source.mkv`:
    `e8e3d717566d815a0c18123ad1c32cf519c7c97d0bf014bda85aefcfb5b20285`

## Required end-to-end test register

| ID | Required test | Result | Command/procedure and evidence |
| --- | --- | --- | --- |
| A | RTSP publisher → MediaMTX → RTMP → SRS | PASS | FFmpeg published the canonical AAC fixture with `-re -stream_loop -1 -map 0:v:0 -map 0:a:0 -c copy -f rtsp -rtsp_transport tcp` to `rtsp://<dev-user>:<dev-password>@127.0.0.1:8554/live/camera-aac-rtsp`. MediaMTX logged H.264/AAC tracks and forwarding to `rtmp://srs:1935/live/camera-aac-rtsp`; SRS logged the source and produced HLS. |
| B | RTSPS publisher → MediaMTX → RTMP → SRS | PASS | A 15-second FFmpeg publish used `-tls_verify 1 -ca_file infra/mediamtx/certificates/server.crt`, TCP transport, and `rtsps://<dev-user>:<dev-password>@127.0.0.1:8322/live/camera-aac-rtsps`. MediaMTX logged an RTSPS publishing session and the expected RTMP destination; SRS produced H.264/AAC-LC HLS. |
| C | HLS playback in external Base Player | PASS | The existing Base Player at `D:\OpalLive\MediaPipelineLayer\player` played `http://127.0.0.1:8080/live/camera-aac-rtsp.m3u8`. The 1280×720 player reported `Live`, playback time advanced, and no browser errors were observed. |
| D | WHEP playback and WebRTC media/ICE connectivity in external Base Player | PASS | The existing player opened `http://127.0.0.1:1985/rtc/v1/whep/?app=live&stream=camera-aac-rtsp`. The selected active peer reached ICE-connected; inbound audio/video packet counters and decoded video frames increased. One initial probe selected a closed peer; the repeat selected the active peer and passed. |
| E | Canonical H.264 + AAC-LC input and forwarded codec inspection | PASS | The fixture was inspected with `ffprobe`; MediaMTX identified H.264 and MPEG-4 Audio, SRS logged `vcodec=7, acodec=10`, and SRS HLS `ffprobe` reported H.264 High 1280×720 plus AAC-LC stereo at 48 kHz. No transcoding was used. |
| F | Canonical H.264 + Opus input and forwarded codec inspection | FAIL — COMPATIBILITY LIMIT | FFmpeg published the unchanged Opus fixture by RTSP to `live/camera-opus-rtsp`. MediaMTX identified H.264/Opus and attempted native RTMP forwarding. SRS repeatedly rejected audio as `unsupported audio codec=9(Other)`; the RTMP publish was torn down and no HLS playlist was produced (HTTP 404). This is an SRS RTMP codec incompatibility, not a Docker or TLS failure. No correction is permitted without changing the fixed SRS/forwarding/no-transcoding decisions; Opus-over-gateway remains unsupported. |
| G | Publisher disconnect/reconnect forwarding recovery | PASS | The FFmpeg publisher on `live/camera-aac-rtsp` was stopped, then restarted on the same path with the canonical AAC fixture and the same RTSP/TCP copy command. SRS logged publish cleanup followed by a new RTMP connection and `hls: recover stream`; MediaMTX logged a new publisher session and forwarding destination, and HLS returned. Recovery duration was not measured independently of the manual restart interval. |
| H | Multiple independent paths and stream isolation | PASS | While `camera-aac-rtsp` remained active, a second FFmpeg AAC publisher ran for 25 seconds at `live/camera-aac-isolation` using the same RTSP/TCP copy command. SRS's stream API reported both paths concurrently; each HLS playlist returned HTTP 200, and MediaMTX/SRS logs showed distinct forwarding destinations. |
| I | TLS certificate chain, hostname, and RTSPS handshake validation | PASS | The generated certificate and private key matched; SANs covered `localhost` and `127.0.0.1`; dates were valid. FFmpeg verified the local certificate with `-tls_verify 1 -ca_file ...server.crt`, and an OpenSSL TLS 1.3 handshake plus RTSP OPTIONS request succeeded. Private-key contents were not displayed. |
| J | Direct RTMP → SRS baseline versus RTSP/RTSPS gateway | PASS — SINGLE SAMPLE | With the same canonical AAC fixture and `-re -stream_loop -1 -map 0:v:0 -map 0:a:0 -c copy`, FFmpeg published directly to `rtmp://127.0.0.1:1935/live/j-direct-final`, by RTSP/TCP to `rtsp://<dev-user>:<dev-password>@127.0.0.1:8554/live/j-rtsp-final`, and by certificate-verified RTSPS/TCP (`-tls_verify 1 -ca_file ...server.crt`) to `rtsps://<dev-user>:<dev-password>@127.0.0.1:8322/live/j-rtsps-final`. Time from publisher process start to an HLS media playlist containing segments was 2,047 ms direct, 3,769 ms via RTSP, and 3,711 ms via RTSPS. After eight seconds of output, all three `ffprobe` results were H.264 High 1280×720 plus AAC-LC stereo 48 kHz. This is one local startup sample per route, not a latency or quality benchmark. |

## Measurements

No acceptance thresholds were invented. Only J's single-sample startup time
was measured. Glass-to-glass latency, A/V synchronization, frame and audio
continuity, and playback buffering were not instrumented. The player playback
and WebRTC counters are functional observations, not those measurements.
SRS logged one audio timestamp correction (`Timestamp 2000=>1987`) during
publishing; without an A/V sync measurement, this is not treated as a sync
pass or a demonstrated playback defect.

| Measurement | Result |
| --- | --- |
| HLS media-playlist availability (J, one sample per route) | 2,047 ms direct RTMP; 3,769 ms via RTSP; 3,711 ms via RTSPS |
| Glass-to-glass latency | Not measured |
| Audio/video synchronization | Not measured |
| Frame continuity | Not measured |
| Audio continuity | Not measured |
| Playback buffering | Not measured |
| Publisher reconnect recovery time | Not measured |
| SRS and MediaMTX CPU/memory consumption | Four `docker stats --no-stream` snapshots during one canonical 720p H.264/AAC RTSP publish: MediaMTX CPU 2.71–4.65%, memory 23.28–24.04 MiB; SRS CPU 3.67–6.43%, memory 26.32–30.84 MiB. This is a short local sample, not a capacity benchmark. |
| HLS storage location | Verified in container at `/dev/shm/srs-hls/live`; generated playlists and TS segments were present on the SRS tmpfs mount. |

The playback and network checks were local-loopback tests. They do not
validate external deployment networking, production certificates, or
production playback conditions. The Opus compatibility failure is unresolved
by design constraints and must be considered when choosing publisher codecs.

## Direct SRS ingestion and configuration flexibility review

| Check | Result | Evidence |
| --- | --- | --- |
| Independent SRS/MediaMTX config mounts | PASS | Compose now accepts `SRS_CONFIG_FILE` and `MEDIAMTX_CONFIG_FILE`; both default to the canonical repository files and use read-only host bind mounts with `create_host_path: false`. |
| Canonical defaults in all environments | PASS | Development, staging, and production templates define both variables as their canonical file paths. |
| Actual development preflight/restart | PASS | `validate-e2e-config.ps1 -EnvFile deploy\dev\.env` found both files. `docker compose ... up -d --force-recreate srs mediamtx --wait --wait-timeout 60` recreated both containers successfully. |
| Missing alternate SRS config | PASS — clear rejection | A temporary environment file named `./infra/srs/config/missing-e2e.conf` produced `SRS configuration file not found: D:\oplbackend\infra\srs\config\missing-e2e.conf` and exit 1. |
| Direct RTMP | PASS | Existing Base Publisher config shape published canonical H.264/AAC to `/live/e2e-direct-rtmp`. SRS API showed the active stream; the HLS media playlist and a 690336-byte TS segment returned HTTP 200. |
| Direct RTMPS | PASS | Existing Base Publisher config shape used the local certificate for `/live/e2e-direct-rtmps`. SRS logged an RTMPS publish and H.264/AAC metadata; the HLS media playlist and a 771740-byte TS segment returned HTTP 200. |
| Direct SRT | PASS | Existing Base Publisher config shape used stream ID `#!::r=live/e2e-direct-srt,m=publish`. SRS logged SRT publish `/live/e2e-direct-srt` with H.264/AAC; the HLS media playlist and a 663264-byte TS segment returned HTTP 200. |
| Direct WHIP | PARTIAL — WHIP pass, HLS unavailable | Existing Base Publisher published canonical H.264/Opus to `http://127.0.0.1:1985/rtc/v1/whip/?app=live&stream=e2e-direct-whip`. SRS returned a WHIP answer, completed DTLS, and logged `Publisher ... established`. The stream API showed the stream. The HLS playlist returned 404. WHIP ingestion succeeded; the cause of the missing HLS output was not established, and the RTMP-forwarding Opus limitation is not attributed to this direct WHIP route. |
| WHEP endpoint/session | PASS | Using the existing Base Player against `http://127.0.0.1:1985/rtc/v1/whep/?app=live&stream=e2e-direct-whip`, a browser WHEP POST established an active session and the UI reached `Live`. |

The HLS, WHEP, RTMP, RTMPS, SRT, and WHIP checks above were
local-loopback endpoint checks. No latency, throughput, synchronization,
concurrency, reconnection-duration, or playback-quality benchmark was
performed.
