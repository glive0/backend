# How to Run OpalLive Simulations (Agent & Developer Guide)

Self-contained guide for running publisher simulations, collecting the 10 viewer-experience metrics, and scoring results against our approved baseline and profiles.

## 1. Prerequisites
- **Docker Engine running** with:
  - `media-infrastructure-dev-srs-1` (`healthy`) — Path A: RTMP (`:1935`), RTMPS (`:1443`), SRT (`:10080/udp`) → HLS (`:8080` / `:8088`).
  - `media-infrastructure-dev-mediamtx-1` — Path B: RTSP (`:8554`), RTSPS (`:8322`) → HLS (`:8888`); Path C: WHIP (`:8889/hls/<key>/whip`) → Opus→AAC → HLS (`:8888/whip_hls/<key>/index.m3u8`); Path D: WHIP (`:8889/rtc/<key>/whip`) → WHEP (`:8889/rtc/<key>/whep`).
- **Python venv:** `tools/simulation/e2e/.venv/Scripts/python.exe`
- **FFmpeg / FFprobe** on `PATH`.
- **Viewer Dev Server running** on `http://127.0.0.1:5173/` during benchmarks:
  ```powershell
  Set-Location tools/simulation/viewer
  npm run dev -- --host 127.0.0.1 --port 5173
  ```

## 2. Frozen Baseline Configuration
- **Publisher GOP:** `2 s` (`strict_gop: true`) in [default.yaml](file:///d:/oplbackend/tools/simulation/publisher/configs/default.yaml).
- **HLS Segment Duration:** `2 s` in [srs.conf](file:///d:/oplbackend/infra/srs/config/srs.conf) (`hls_fragment 2; hls_window 16;`) and [mediamtx.yml](file:///d:/oplbackend/infra/mediamtx/config/mediamtx.yml) (`hlsSegmentDuration: 2s; hlsSegmentCount: 8;`).
- **Player HLS.js (`EXP-01`):** `liveSyncDuration: 3`, `liveMaxLatencyDuration: 8`, `maxLiveSyncPlaybackRate: 1.08`, `maxBufferLength: 6`, `maxMaxBufferLength: 10`, `backBufferLength: 4`, `startFragPrefetch: true`, `lowLatencyMode: false`, `liveDurationInfinity: true` in [App.tsx](file:///d:/oplbackend/tools/simulation/viewer/src/App.tsx).

## 3. Approved Publisher Profiles
All profiles inherit [default.yaml](file:///d:/oplbackend/tools/simulation/publisher/configs/default.yaml) (`H.264 Main`, `CBR`, `software`, `0 B-frames`, `yuv420p`, `AAC-LC 128k` / `Opus 128k` for WHIP @ `48 kHz` stereo, `landscape`, `ABR disabled`, `strict_gop: true`):

| Profile (`--profile`) | Resolution | FPS | Video Bitrate | GOP | Purpose |
|---|---|---|---|---|---|
| `default_720p30` | `1280x720` | `30` | `2500k` | `2 s` | Canonical baseline |
| `low_360p30` | `640x360` | `30` | `600k` | `2 s` | Low bandwidth / constrained devices |
| `medium_480p30` | `854x480` | `30` | `1000k` | `2 s` | Moderate mobile streaming |
| `high_1080p30` | `1920x1080` | `30` | `4500k` | `2 s` | Full HD workload |
| `hfr_720p60` | `1280x720` | `60` | `4000k` | `2 s` | High motion / dropped-frame testing |
| `low_latency_720p30` | `1280x720` | `30` | `2500k` | `1 s` | Startup & latency optimization |
| `ultra_hd_4k30` | `3840x2160` | `30` | `15000k` | `2 s` | 4K workload *(check `fixture_fidelity`)* |

## 4. Running Benchmarks ([run_benchmark.py](file:///d:/oplbackend/tools/simulation/run_benchmark.py))

Valid `--protocol` values: `rtmp`, `rtmps`, `srt`, `rtsp`, `rtsps`, `whip` (Path C: WHIP→HLS), `whip_whep` (Path D: WHIP→WHEP).

### Default 60 s Steady-State Run
```powershell
tools/simulation/e2e/.venv/Scripts/python.exe tools/simulation/run_benchmark.py `
  --profile default_720p30 --protocol rtmp --duration 60
```

### Run Any Approved Profile or Override
```powershell
tools/simulation/e2e/.venv/Scripts/python.exe tools/simulation/run_benchmark.py `
  --profile high_1080p30 --protocol srt --duration 60
```
With custom parameter overrides:
```powershell
tools/simulation/e2e/.venv/Scripts/python.exe tools/simulation/run_benchmark.py `
  --profile default_720p30 --protocol whip --duration 60 `
  --set video.orientation=portrait --set video.resolution=720x1280
```

### Include Controlled Outage Recovery Test
```powershell
tools/simulation/e2e/.venv/Scripts/python.exe tools/simulation/run_benchmark.py `
  --profile default_720p30 --protocol rtmp --duration 60 --with-recovery
```
- Default outage: `18 s` (HLS) / `4 s` (WHEP). Override with `--outage-seconds <N>`.
- If the player buffer absorbs the outage without stalling, `10_recovery_time_ms` stays `null` (excluded from scoring) and `buffer_absorbed_outage: true` is recorded.

### Dry-Run Publisher Command Only ([publish.py](file:///d:/oplbackend/tools/simulation/publisher/publish.py))
```powershell
tools/simulation/e2e/.venv/Scripts/python.exe tools/simulation/publisher/publish.py `
  --profile ultra_hd_4k30 --set transport.protocol=rtmp --dry-run
```

### Optional: Live Laptop-Cam WHIP Add-On ([webcast/control.py](file:///d:/oplbackend/tools/simulation/webcast/control.py))
```powershell
tools/simulation/e2e/.venv/Scripts/python.exe tools/simulation/webcast/control.py `
  --path rtc/webcast_001 --duration 60 --with-viewer
```
*(Add `--fake-cam --headless` for automated synthetic camera checks.)*

## 5. Metric Scoring System ([expectations.yaml](file:///d:/oplbackend/tools/simulation/publisher/configs/expectations.yaml) + [scoring.py](file:///d:/oplbackend/tools/simulation/publisher/scoring.py))

[expectations.yaml](file:///d:/oplbackend/tools/simulation/publisher/configs/expectations.yaml) is the **single source of truth** (no hardcoded weights, targets, or grade bands in code).

### Weights & Expectations (100% Total)
| Metric Key | Direction | Target (HLS / WHEP) | Weight | Notes |
|---|---|---|---:|---|
| `startup_time_ms` | `lower_is_better` | `<= 3000 ms` | `12%` | Time to first frame |
| `playback_success_rate_pct` | `higher_is_better` | `>= 99.0%` | `15%` | Critical failure if `0%` |
| `glass_to_glass_latency_ms` | `lower_is_better` | `<= 5000 ms` / `<= 1000 ms` | `18%` | Scored using `p50` median |
| `rebuffering_ratio_pct` | `lower_is_better` | `<= 0.5%` | `10%` | Buffering / observed duration |
| `rebuffering_count` | `lower_is_better` | `<= 1.0` per `600 s` | `5%` | Scaled to `rate_window_s: 600.0` |
| `playback_continuity_pct` | `higher_is_better` | `>= 99.0%` | `10%` | Critical failure if `0%` |
| `dropped_frame_ratio_pct` | `lower_is_better` | `<= 1.0%` | `8%` | Cumulative browser drops |
| `video_freeze_duration_ms` | `lower_is_better` | `<= 500 ms` | `7%` | Unexpected freeze duration |
| `av_sync_ms` | `lower_is_better` | `<= 80 ms` (`use_abs: true`) | `5%` | Absolute audio/video offset |
| `recovery_time_ms` | `lower_is_better` | `<= 2000 ms` | `10%` | Excluded when not triggered |

### Formula, Normalization & Caps
- `lower_is_better`: `10.0` if `actual <= 0`, else `min(10.0, (expected / actual) * 10.0)`.
- `higher_is_better`: `0.0` if `actual <= 0`, else `min(10.0, (actual / expected) * 10.0)`.
- **N/A Normalization:** Any `null` or non-applicable metric has its weight removed and remaining weights normalized to `100%`.
- **Critical Failure Cap:** If `playback_success_rate_pct <= 0` (or `null`) or `playback_continuity_pct <= 0`, overall score is capped at `2.0` (`Poor`).
- **Grades:** `9.0–10.0` Excellent | `8.0–8.9` Very Good | `7.0–7.9` Good | `6.0–6.9` Average | `5.0–5.9` Below Average | `< 5.0` Poor.
- **Targets Met (`X/N`):** Count of applicable metrics scoring `10.0` (meeting or beating target).

## 6. Output Format & Git Hygiene
- Report tables using the exact compact headers defined in [README.md](file:///d:/oplbackend/tools/simulation/README.md):
  `Path | Server | Startup | Success | G2G(Server+Player) (s) | Rebuf% | Rebuf# | Continuity | Drop% | Freeze | AVSync | Recovery | Targets | Score | Grade`
- Milliseconds: `X.X ms` | Percentages: `X.X%` | G2G: `Total (Residual + Player)` in seconds (`X.X (X.X + X.X)` for HLS; `X.X (N/A)` for WHEP).
- Raw artifacts are written to `tools/simulation/runs/` (**gitignored**). Do not commit raw `.ts` segments or telemetry dumps; only update the latest Default baseline table in [README.md](file:///d:/oplbackend/tools/simulation/README.md) when requested.

## 7. Quick Verification (Unit Tests)
```powershell
tools/simulation/e2e/.venv/Scripts/python.exe -m unittest discover -s tools/simulation/publisher/tests -v
tools/simulation/e2e/.venv/Scripts/python.exe -m unittest discover -s tools/simulation/e2e/tests -v
Set-Location tools/simulation/viewer; npm test; npm run build
```
