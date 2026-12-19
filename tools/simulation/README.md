# OpalLive Simulation Workspace

Simulation tools for validating OpalLive's media infrastructure (`SRS` + `MediaMTX`) and viewer experience using FFmpeg-driven publisher simulation, reusable media fixtures, and the Video.js + HLS.js / WHEP viewer.

> **Agent & Developer Run Guide:** See [HOW_TO_RUN.md](file:///d:/oplbackend/tools/simulation/HOW_TO_RUN.md) for commands, approved profiles, and the metric scoring system.

## Strict Server Responsibility Separation

MediaMTX and SRS have strictly separated responsibilities with **no cross-forwarding** between them:

### 1. SRS (`infra/srs/config/srs.conf`) — RTMP / RTMPS / SRT → Always HLS
- **Handled exclusively by SRS** (`ossrs/srs:v7.0-b0`):
  - **RTMP** (`:1935`) → HLS (`:8080` / `:8088`, `/dev/shm/srs-hls/live/`)
  - **RTMPS** (`:1443`) → HLS (`:8080` / `:8088`, `/dev/shm/srs-hls/live/`)
  - **SRT** (`:10080/udp`) → HLS (`:8080` / `:8088`, `/dev/shm/srs-hls/live/`)
- WebRTC (`rtc_server` / `rtc`) is **removed** from SRS.

### 2. MediaMTX (`infra/mediamtx/config/mediamtx.yml`) — WHIP & RTSP/RTSPS
- **Handled exclusively by MediaMTX** (`bluenviron/mediamtx:1.20.0-ffmpeg`):
  - **WHIP → HLS** (`:8889/hls/<key>/whip`): Bundled FFmpeg hook copies H.264 (`-c:v copy`) and converts Opus → AAC (`48 kHz`) into internal `whip_hls/<key>`, served as HLS on `:8888` (`/dev/shm/mediamtx-hls/whip_hls/`).
  - **WHIP → WHEP** (`:8889/rtc/<key>/whip` or `:8889/hls/<key>/whip`): Direct WebRTC WHEP playback (`:8889` + `:8189/udp`) with no FFmpeg or HLS.
  - **Simultaneous WHIP → WHEP + HLS**: A single WHIP ingest on `hls/<key>` feeds both direct WHEP playback (`hls/<key>/whep`) and FFmpeg-converted HLS (`whip_hls/<key>/index.m3u8`) simultaneously.
  - **RTSP / RTSPS → HLS** (`:8554` / `:8322`, `live/<key>`): Direct MediaMTX HLS generation on `:8888` (`/dev/shm/mediamtx-hls/live/`).
- RTMP, SRT, MoQ, and SRS-forwarding/stale static pull paths are **disabled/removed** from MediaMTX.

## Directory Layout
- [publisher/](file:///d:/oplbackend/tools/simulation/publisher/) — 20-parameter FFmpeg-driven publisher simulator (`configs/default.yaml`, scenario YAMLs, media downloader/resolver).
- [media/](file:///d:/oplbackend/tools/simulation/media/) — Canonical, multi-resolution, portrait/landscape media fixtures and `manifest.json`.
- [viewer/](file:///d:/oplbackend/tools/simulation/viewer/) — Video.js 10.8.0 + React + `hls.js@1.7.4` + WHEP player.
- [e2e/](file:///d:/oplbackend/tools/simulation/e2e/) — Reference E2E orchestrator, Playwright `browser_driver.py`, collectors, and metric calculators.

## Collected Viewer-Experience Metrics
1. **Startup Time**
2. **Playback Success Rate**
3. **Glass-to-Glass Latency** (`Server/Upstream + Player` breakdown)
4. **Rebuffering Ratio**
5. **Rebuffering Count**
6. **Playback Continuity**
7. **Dropped Frame Ratio**
8. **Video Freeze Duration**
9. **Audio/Video Synchronization**
10. **Recovery Time**

## Standard Output Structure (For All Agents)

Every simulation report **must** use the following profile-grouped table format with compact, human-readable headers (do **not** include internal `UX-` / `MQ-` codes in column names):

1. **Profile Header:** Name the profile (`Default`, `30FPS`, or scenario name) followed by a one-line summary of the active dimensions/parameters (resolution, FPS, bitrate, rate control, codec/profile, GOP, audio, orientation).
2. **Rows:** One row per path (`RTMP`, `RTMPS`, `SRT`, `RTSP`, `RTSPS`, `WHIP (HLS)`, `WHIP (WHEP)`).
3. **Columns & Formatting Rules:**
   - `Path`: Transport/delivery path name.
   - `Server`: `SRS` or `MediaMTX`.
   - `Startup`: Time to first frame, rounded to 1 decimal in ms (`X.X ms`).
   - `Success`: Playback startup success rate (`X.X%`).
   - `G2G(Server+Player) (s)`: Glass-to-glass latency (`p50` median in **seconds**), formatted as `Total (Residual + Player)` with 1 decimal each (e.g., `6.4 (0.8 + 5.6)`). `Residual` (`g2g - hls.latency*1000`) reflects segment-close-to-playlist-refresh delay, while `Player` (`hls.latency`) includes segment accumulation + live-edge buffer. Use `X.X (N/A)` for WHEP if server/player split is not separated.
   - `Rebuf%`: Percentage of observed playback spent buffering (`X.X%`).
   - `Rebuf#`: Integer count of rebuffering interruptions (`0`, `1`, ...).
   - `Continuity`: Playback continuity percentage (`X.X%`).
   - `Drop%`: Dropped frame ratio (`X.X%`).
   - `Freeze`: Total unexpected video freeze duration in ms (`X.X ms`).
   - `AVSync`: Audio/video sync offset in ms (`X.X ms`).
   - `Recovery`: Recovery time after interruption in ms (`X.X ms`), or `—` if no stall occurred.
   - `Targets`: Count of applicable expectations met (`X/N`, e.g. `7/9`).
   - `Score`: Weighted 0–10 score (`X.X`), normalized over applicable weights (excluding `—` / N/A metrics such as un-triggered `Recovery`).
   - `Grade`: Qualitative rating (`Excellent` 9.0–10.0, `Very Good` 8.0–8.9, `Good` 7.0–7.9, `Average` 6.0–6.9, `Below Average` 5.0–5.9, `Poor` < 5.0; capped at `<= 2.0 / Poor` on critical playback failure such as `0%` `Success` or `Continuity`).
   - Use `—` for unmeasured/not-triggered values and `*Pending*` for paths not yet run.

### Scoring Weights & Implementation
Configured via [expectations.yaml](file:///d:/oplbackend/tools/simulation/publisher/configs/expectations.yaml) and evaluated by [scoring.py](file:///d:/oplbackend/tools/simulation/publisher/scoring.py) (`weight`, `direction`, `applicability`, `expected_hls`, `expected_whep`):
- **Weights (100% total):** `Startup` 12% (`<=3s`), `Success` 15% (`>=99%`), `G2G` 18% (`<=5s` HLS / `<=1s` WHEP), `Rebuf%` 10% (`<=0.5%`), `Rebuf#` 5% (`<=1/10m`), `Continuity` 10% (`>=99%`), `Drop%` 8% (`<=1%`), `Freeze` 7% (`<=0.5s`), `AVSync` 5% (`<=80ms`), `Recovery` 10% (`<=2s`).
- **Formula:** `min(10, Expected / Actual * 10)` for `lower_is_better`; `min(10, Actual / Expected * 10)` for `higher_is_better`.
- **N/A Normalization:** Excluded or non-applicable metrics have their weight removed and remaining weights normalized to 100%.
- **Critical Failure Cap:** `Success == 0%` or `Continuity == 0%` caps overall score at `2.0` (`Poor`).

### Template

```markdown
### Profile: **<Profile Name>**
*(<Resolution>, <FPS> FPS, <Bitrate> <RateControl>, <VideoCodec> <Profile>, GOP <N>s, <AudioCodec> <AudioBitrate> @ <SampleRate> Hz, <Orientation>)*

| Path | Server | Startup | Success | G2G(Server+Player) (s) | Rebuf% | Rebuf# | Continuity | Drop% | Freeze | AVSync | Recovery | Targets | Score | Grade |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **RTMP** | SRS | X.X ms | X.X% | X.X (X.X + X.X) | X.X% | 0 | X.X% | X.X% | X.X ms | X.X ms | — | X/N | X.X | Very Good |
| **RTMPS** | SRS | X.X ms | X.X% | X.X (X.X + X.X) | X.X% | 0 | X.X% | X.X% | X.X ms | X.X ms | — | X/N | X.X | Very Good |
| **SRT** | SRS | X.X ms | X.X% | X.X (X.X + X.X) | X.X% | 0 | X.X% | X.X% | X.X ms | X.X ms | — | X/N | X.X | Very Good |
| **RTSP** | MediaMTX | X.X ms | X.X% | X.X (X.X + X.X) | X.X% | 0 | X.X% | X.X% | X.X ms | X.X ms | — | X/N | X.X | Very Good |
| **RTSPS** | MediaMTX | X.X ms | X.X% | X.X (X.X + X.X) | X.X% | 0 | X.X% | X.X% | X.X ms | X.X ms | — | X/N | X.X | Very Good |
| **WHIP (HLS)** | MediaMTX | X.X ms | X.X% | X.X (X.X + X.X) | X.X% | 0 | X.X% | X.X% | X.X ms | X.X ms | — | X/N | X.X | Very Good |
| **WHIP (WHEP)** | MediaMTX | X.X ms | X.X% | X.X (N/A) | X.X% | 0 | X.X% | X.X% | X.X ms | — | — | X/N | X.X | Very Good |
```

## Latest Default Baseline (720p30)

### Profile: **Default – 720p30** *(60 s Steady-State, Frozen `2 s` GOP / `2 s` HLS + `EXP-01 3/8`)*
*(1280×720, 30 FPS, 2500k CBR, H.264 Main, 0 B-frames, YUV420P, GOP 2s, 48 kHz stereo, Landscape; `AAC-LC` on RTMP/RTMPS/SRT/RTSP/RTSPS, `Opus → AAC-LC` on WHIP (HLS), `Opus` on WHIP (WHEP))*

| Path | Server | Startup | Success | G2G(Server+Player) (s) | Rebuf% | Rebuf# | Continuity | Drop% | Freeze | AVSync | Recovery | Targets | Score | Grade |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **RTMP** | SRS | 4517.2 ms | 100.0% | 4.6 (0.2 + 4.4) | 0.0% | 0 | 100.0% | 1.0% | 0.0 ms | -1.2 ms | — | 8/9 | **9.6** | **Excellent** |
| **RTMPS** | SRS | 3970.0 ms | 100.0% | 7.7 (1.6 + 6.2) | 0.0% | 0 | 100.0% | 0.8% | 0.0 ms | 0.4 ms | — | 7/9 | **9.0** | **Excellent** |
| **SRT** | SRS | 4045.0 ms | 100.0% | 7.2 (1.2 + 6.0) | 0.0% | 0 | 100.0% | 0.6% | 0.0 ms | 0.2 ms | — | 7/9 | **9.1** | **Excellent** |
| **RTSP** | MediaMTX | 3722.8 ms | 100.0% | 6.5 (1.7 + 4.8) | 0.0% | 0 | 100.0% | 0.8% | 0.0 ms | 4.2 ms | — | 7/9 | **9.3** | **Excellent** |
| **RTSPS** | MediaMTX | 2700.6 ms | 100.0% | 5.2 (1.8 + 3.5) | 0.0% | 0 | 100.0% | 0.7% | 0.0 ms | -11.9 ms | — | 8/9 | **9.9** | **Excellent** |
| **WHIP (HLS)** | MediaMTX | 4696.2 ms | 100.0% | 6.9 (1.0 + 5.9) | 0.0% | 0 | 100.0% | 2.2% | 0.0 ms | -4.0 ms | — | 6/9 | **8.5** | **Very Good** |
| **WHIP (WHEP)** | MediaMTX | 5298.5 ms | 100.0% | 0.3 (N/A) | 0.0% | 0 | 100.0% | 4.4% | 0.0 ms | — | — | 6/8 | **8.7** | **Very Good** |
