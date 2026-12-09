# Local Environment Readiness & Availability (`benchmark/e2e`)

**Status:** **READY** (Verified `2026-12-10`)  
This document records the verified local environment for any engineer or AI agent starting Phase 1 (`MED-18`, `MED-19`, `MED-20`).

---

## 1. Verified Tooling & Paths

| Component | Version / Path | Status |
|---|---|---|
| **Repository Root** | `D:\oplbackend` (branch `main` / `dev` / `staging`) | Ready |
| **Python** | `3.15.0` | Ready |
| **Virtual Environment** | `D:\oplbackend\benchmark\e2e\.venv` (`.venv\Scripts\python.exe`) | Ready |
| **Python Playwright** | `1.65.3` (installed in `.venv`) | Ready |
| **PyYAML** | `6.0.4` (installed in `.venv`) | Ready |
| **Chrome** | `158.0.0.0` (`C:\Program Files\Google\Chrome\Application\chrome.exe`) | Ready (`rVFC` & `gVPQ` verified in headed/headless) |
| **FFmpeg / ffprobe** | `9.1-full_build-www.gyan.dev` | Ready |
| **Docker / Compose** | `Docker 29.9.1`, `compose.yaml` | Ready |
| **SRS** | `ossrs/srs:v7.0-b0` (`7.0.218`), HTTP API `:1985` | Running (healthy) |
| **MediaMTX** | `bluenviron/mediamtx:1.20.0-ffmpeg` (`api: false`, `sourceOnDemand: false`) | Running |
| **Base Player** | `D:\oplbackend\benchmark\player` (`node_modules` present, Vite `:5173`) | Ready |
| **Canonical Media** | `benchmark/media/fixtures/canonical/Media-01/source.mkv` (H.264 + AAC-LC) & `Media-02/source.mkv` (H.264 + Opus) | Ready |

---

## 2. Quick-Start Activation

```powershell
# Use the dedicated E2E Python interpreter
D:\oplbackend\benchmark\e2e\.venv\Scripts\python.exe --version

# Verify SRS API
Invoke-RestMethod -Uri "http://localhost:1985/api/v1/versions"

# Start Base Player dev server (when needed)
cd D:\oplbackend\benchmark\player
npm run dev
```

*(Note: `.venv/`, `__pycache__/`, `*.pyc`, and `runs/` are git-ignored via `benchmark/e2e/.gitignore`.)*
