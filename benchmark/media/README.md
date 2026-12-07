# Benchmark Media Library (`benchmark/media`)

Standalone, reusable media library for OpalLive and MediaPipelineLayer benchmarking with **FFmpeg** as the simulated publisher and `benchmark/player` as the test player.

## 1. Which Media Is For What (Agent Selection Guide)

| Benchmark Purpose | Media ID | Local Path (`benchmark/media/...`) | Specs & Notes |
|---|---|---|---|
| **RTSP / RTSPS → MediaMTX → SRS → HLS** | `Media-01` | `fixtures/canonical/Media-01/source.mkv` | 720p30 CFR, H.264 High@L3.1, AAC-LC 48 kHz 2ch, 30m, 60f GOP, 0 B-frames |
| **SRT → SRS → HLS** | `Media-01` | `fixtures/canonical/Media-01/source.mkv` | 720p30 CFR, H.264 + AAC-LC, 30m |
| **RTMP / RTMPS → SRS → HLS** | `Media-01` | `fixtures/canonical/Media-01/source.mkv` | 720p30 CFR, H.264 + AAC-LC, 30m |
| **WHIP → SRS → WHEP & HLS** | `Media-02` | `fixtures/canonical/Media-02/source.mkv` | 720p30 CFR, H.264 + Opus 48 kHz 2ch, 30m (Opus may require transcode for HLS) |
| **Low-bandwidth (360p30)** | `ext-360p30` | `fixtures/resolution/360p30/source.mp4` | 640x360, 30/1 CFR, H.264 High, 301.6 kbps, AAC 48 kHz 2ch, 30m |
| **Standard mobile (480p30)** | `ext-480p30` | `fixtures/resolution/480p30/source.mp4` | 854x480, 30/1 CFR, H.264 High, 401.4 kbps, AAC 48 kHz 2ch, 30m |
| **Full HD (1080p30)** | `ext-1080p30` | `fixtures/resolution/1080p30/source.mp4` | 1920x1080, 30/1 CFR, H.264 High, 964.5 kbps, AAC 48 kHz 2ch, 30m |
| **High frame rate (1080p60)** | `ext-1080p60` | `fixtures/framerate/1080p60/source.mp4` | 1920x1080, 60/1 CFR, H.264 High, 4547.9 kbps, AAC 48 kHz 2ch, 10s |
| **Short 10s smoke tests** | `ext-qable-360p-10s`, `ext-qable-720p-10s`, `ext-qable-1080p-10s` | `fixtures/.../qable-*.mp4` | 10s H.264 + AAC 48 kHz 1ch (mono) |
| **Natural-content / motion complexity** | `ext-bbb-1080p30` | `fixtures/real-content/big-buck-bunny/bbb_sunflower_1080p_30fps_normal.mp4` | 1920x1080, 30/1 CFR, H.264 High, 2998.7 kbps, MP3 48 kHz 2ch, 634.6s (CC BY 3.0) |

### Ingest & Delivery Policy
- **RTSP, RTSPS, SRT, RTMP, RTMPS:** HLS delivery only (`rtmp_to_rtc off` in `srs.conf`).
- **WHIP:** Supports both **HLS** and **WHEP** delivery.

## 2. Quick Start: Local Fixtures & Validation

All media binaries live locally under `fixtures/` (copied locally or downloaded via `setup-media.ps1` for external assets). GitHub stores only metadata, `manifest.json`, SHA-256 checksums, and scripts.

```powershell
cd D:\oplbackend\benchmark\media

# Download specific external fixtures (e.g. 360p, 480p, 1080p30, 1080p60)
powershell -ExecutionPolicy Bypass -Command "& '.\scripts\setup-media.ps1' -Ids @('ext-360p30','ext-480p30','ext-1080p30','ext-1080p60')"

# Validate local/downloaded files with ffprobe and SHA-256 against manifest.json
powershell -ExecutionPolicy Bypass -File .\scripts\validate-media.ps1
```

## 3. How to Use Media Files for Testing (FFmpeg Publisher + Player)

Always run FFmpeg with `-re` (real-time pacing) and `-stream_loop -1` (continuous loop for short/repeated tests).

### A. Publish to MediaMTX (RTSP / RTSPS → SRS → HLS)
```powershell
# RTSP (:8554)
ffmpeg -re -stream_loop -1 -i .\fixtures\canonical\Media-01\source.mkv -c copy -f rtsp -rtsp_transport tcp rtsp://publisher:<password>@localhost:8554/live/test

# RTSPS (:8322)
ffmpeg -re -stream_loop -1 -i .\fixtures\canonical\Media-01\source.mkv -c copy -f rtsp -rtsp_transport tcp rtsps://publisher:<password>@localhost:8322/live/test
```

### B. Publish to SRS (RTMP / RTMPS / SRT → HLS)
```powershell
# RTMP (:1935)
ffmpeg -re -stream_loop -1 -i .\fixtures\canonical\Media-01\source.mkv -c copy -f flv rtmp://localhost:1935/live/test

# SRT (:10080)
ffmpeg -re -stream_loop -1 -i .\fixtures\canonical\Media-01\source.mkv -c copy -f mpegts "srt://localhost:10080?streamid=#!::r=live/test,m=publish"
```

### C. Play & Verify in Benchmark Player (`D:\oplbackend\benchmark\player`)
1. Start the player: `cd D:\oplbackend\benchmark\player; npm run dev`
2. Open the HLS stream directly:
   ```text
   http://localhost:5173/?protocol=hls&url=http%3A%2F%2Flocalhost%3A8080%2Flive%2Ftest.m3u8&autoconnect=1
   ```
3. Or open a WHEP stream (WHIP-ingested only):
   ```text
   http://localhost:5173/?protocol=whep&url=http%3A%2F%2Flocalhost%3A1985%2Frtc%2Fv1%2Fwhep%2F%3Fapp%3Dlive%26stream%3Dtest&autoconnect=1
   ```
