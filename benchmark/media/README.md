# Benchmark Media Library (`benchmark/media`)

Standalone, reusable media library for OpalLive and MediaPipelineLayer benchmarking with **FFmpeg** as the simulated publisher.

## Selection Matrix

| Benchmark purpose | Recommended media |
|---|---|
| RTSP/RTSPS → SRS → HLS | `Media-01` (H.264 720p30 + AAC-LC) |
| SRT → SRS → HLS | `Media-01` (H.264 720p30 + AAC-LC) |
| RTMP/RTMPS → SRS → HLS | `Media-01` (H.264 720p30 + AAC-LC) |
| WHIP → SRS → HLS/WHEP | `Media-02` (H.264 720p30 + Opus, subject to HLS audio compatibility) |
| Resolution performance | `ext-360p30`, `ext-480p30`, `Media-01` (720p30), `ext-1080p30` |
| Frame-rate performance | `ext-1080p30` and `ext-1080p60` |
| Long-duration stability | `Media-01`, `Media-02` (30-minute canonical), or `ext-30m-stability` |
| Short smoke testing | `ext-qable-360p-10s`, `ext-qable-720p-10s`, `ext-qable-1080p-10s` |
| Natural-content viewing experience | `ext-bbb-1080p30` (Big Buck Bunny, CC BY 3.0) |

### Ingest & Delivery Policy
- **RTSP, RTSPS, SRT, RTMP, RTMPS:** HLS delivery only.
- **WHIP:** Supports both HLS and WHEP delivery.

## Canonical vs. Supplementary Assets

- **Canonical (`fixtures/canonical/Media-01`, `Media-02`):** 30-minute synthetic H.264/AVC (`1280x720`, `30/1 CFR`, `60`-frame GOP, `0` B-frames) Matroska files with synchronized 10-second visual/audio markers. Their metadata and SHA-256 checksums are preserved in `metadata.json` and `manifest.json`. Binary `.mkv` files are not committed to Git.
- **Supplementary External (`sources/remotion.json`, `sources/qable.json`, `sources/blender.json`):** Only URLs and metadata are stored in Git. All 12 candidate URLs were verified HTTP `200` on `2026-12-07`.

## Quick Start: Local Fixtures & Validation

All media binaries live locally under `fixtures/` (copied locally or downloaded via `setup-media.ps1` for external assets). GitHub stores only metadata, `manifest.json`, SHA-256 checksums, and scripts.

```powershell
cd D:\oplbackend\benchmark\media

# Download specific external fixtures (e.g. 360p, 480p, 1080p30, 1080p60)
powershell -ExecutionPolicy Bypass -Command "& '.\scripts\setup-media.ps1' -Ids @('ext-360p30','ext-480p30','ext-1080p30','ext-1080p60')"

# Validate local/downloaded files with ffprobe and SHA-256 against manifest.json
powershell -ExecutionPolicy Bypass -File .\scripts\validate-media.ps1
```

## Using a Fixture with FFmpeg Publisher

```powershell
# Example: Publish Media-01 to MediaMTX RTSP
ffmpeg -re -stream_loop -1 -i .\fixtures\canonical\Media-01\source.mkv -c copy -f rtsp rtsp://publisher:<password>@localhost:8554/live/test

# Example: Publish Media-01 to SRS RTMP
ffmpeg -re -stream_loop -1 -i .\fixtures\canonical\Media-01\source.mkv -c copy -f flv rtmp://localhost:1935/live/test
```
