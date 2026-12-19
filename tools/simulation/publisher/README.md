# Publisher Simulation Controller (FFmpeg-Driven)

Configuration-driven mobile publisher simulator for OpalLive (`SRS` Path A & `MediaMTX` Paths B–D), aligned with **RootEncoder (Android)** and **HaishinKit (iOS)** supported codecs and transport parameters.

## Structure
- `configs/default.yaml` — Finalized 20-parameter Default (720p30) baseline (ABR disabled by default).
- `configs/profiles/` — Recommended Publisher Profiles inheriting `default.yaml`:
  1. `default_720p30` (1280×720, 30 FPS, 2500k, 2s GOP)
  2. `low_360p30` (640×360, 30 FPS, 600k, 2s GOP)
  3. `medium_480p30` (854×480, 30 FPS, 1000k, 2s GOP)
  4. `high_1080p30` (1920×1080, 30 FPS, 4500k, 2s GOP)
  5. `hfr_720p60` (1280×720, 60 FPS, 4000k, 2s GOP)
  6. `low_latency_720p30` (1280×720, 30 FPS, 2500k, 1s GOP)
  7. `ultra_hd_4k30` (3840×2160, 30 FPS, 15000k, 2s GOP)
- `configs/scenarios/` — Example scenario overrides (`rtmp_720p_landscape.yaml`, `whip_720p_portrait.yaml`, `srt_1080p_landscape.yaml`).
- `config_loader.py` — Deep-merges `default.yaml`, scenario YAML, and CLI overrides; validates codecs, orientation, and protocol compatibility.
- `media_resolver.py` — Resolves local fixtures in `tools/simulation/media/`, downloads missing multi-resolution assets from the web (`manifest.json` or `execution.media_url`), and supports **portrait** & **landscape** fixtures.
- `ffmpeg_builder.py` — Translates the validated 20-parameter config into an FFmpeg command (reusing `tools/simulation/e2e/resolver/path_registry.py`).
- `publish.py` — CLI entry point (`--scenario`, `--set`, `--dry-run`, `--json`).

## Usage

Dry-run a named profile (e.g. `high_1080p30` over `whip`):
```powershell
tools/simulation/e2e/.venv/Scripts/python.exe tools/simulation/publisher/publish.py `
  --profile high_1080p30 `
  --set transport.protocol=whip `
  --dry-run
```

Dry-run a scenario (inspect derived config and FFmpeg command):
```powershell
tools/simulation/e2e/.venv/Scripts/python.exe tools/simulation/publisher/publish.py `
  --scenario tools/simulation/publisher/configs/scenarios/whip_720p_portrait.yaml `
  --dry-run
```

Override parameters from a usecase on the fly:
```powershell
tools/simulation/e2e/.venv/Scripts/python.exe tools/simulation/publisher/publish.py `
  --set transport.protocol=srt `
  --set video.resolution=1920x1080 `
  --set video.orientation=landscape `
  --set video.bitrate=4500k `
  --set srt.latency_ms=120 `
  --set execution.stream_key=uc_01 `
  --dry-run
```

Run tests:
```powershell
tools/simulation/e2e/.venv/Scripts/python.exe -m unittest discover -s tools/simulation/publisher/tests -v
```
