# Eyevinn WHIP Webcast Publisher (Add-On)

Minimal browser-based WHIP publisher add-on powered by `@eyevinn/whip-web-client` (from [Eyevinn/webcast](https://github.com/Eyevinn/webcast)), without touching the existing FFmpeg publisher simulation.

## What Was Kept vs. Excluded
- **Kept:** `@eyevinn/whip-web-client` (`WHIPClient`) + `getUserMedia` camera/mic capture + Vite proxy to MediaMTX `:8889` with auto-injected Basic auth.
- **Excluded:** `@eyevinn/whip-endpoint` (MediaMTX handles WHIP), `@eyevinn/web-player` (OpalLive Video.js viewer handles playback), `aws/`, `Dockerfile`, and `parcel`.

## Auto-Controlled Usage

### Real Laptop Camera (visible Chrome, auto-grants cam/mic):
```powershell
tools/simulation/e2e/.venv/Scripts/python.exe tools/simulation/webcast/control.py `
  --path rtc/webcast_001 --duration 20 --with-viewer
```

### Headless Synthetic Camera Verification:
```powershell
tools/simulation/e2e/.venv/Scripts/python.exe tools/simulation/webcast/control.py `
  --path rtc/webcast_test --duration 10 --fake-cam --headless --with-viewer
```
