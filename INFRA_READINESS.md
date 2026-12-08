# INFRA_READINESS.md

## E2E Infrastructure Readiness Summary

**Purpose:** Record verified end-to-end ingest-to-playback paths for MediaPipelineLayer before formal smoke-test execution.

### 1. E2E Path Results

| E2E Path | Result | Evidence / Remarks |
|---|---|---|
| RTSP Push → MediaMTX → SRS → HLS → Player | Pending E2E playback verification | Infrastructure endpoint verified |
| RTSP Pull → MediaMTX → SRS → HLS → Player | PASS | HLS playlist returned HTTP 200; SRS stream active |
| RTSPS Push → MediaMTX → SRS → HLS → Player | Pending E2E playback verification | Infrastructure endpoint verified |
| RTSPS Pull → MediaMTX → SRS → HLS → Player | PASS | HLS playlist returned HTTP 200; SRS stream active |
| RTMP → SRS → HLS → Player | Pending E2E playback verification | Development endpoint verified |
| RTMPS → SRS → HLS → Player | Pending E2E playback verification | Development TLS connectivity verified |
| SRT → SRS → HLS → Player | Pending E2E playback verification | Infrastructure configuration verified |
| WHIP → SRS → WHEP → Player | Pending E2E playback verification | ICE candidate and UDP connectivity verified |
| WHIP → SRS → HLS → Player | FAIL | SRS build has `--ffmpeg-opus=off`; Opus-to-AAC transcoding is unavailable, preventing HLS packaging |

### 2. Common Infrastructure Checks

| Check | Result |
|---|---|
| Media-01 checksum | PASS |
| Media-02 checksum | PASS |
| RTSP/RTSPS IPv4 connectivity | PASS |
| Development TLS connectivity | PASS |
| SRS ICE candidate configuration | PASS |
| UDP 8000 publishing and firewall | PASS |

### 3. Known Limitation

WHIP-to-HLS requires Opus-to-AAC audio transcoding. The current SRS build does not provide this capability. No transcoding workaround or infrastructure redesign is included in this readiness phase.

### 4. Readiness Conclusion

RTSP/RTSPS Pull-to-HLS paths have verified end-to-end playlist availability. WHIP-to-HLS has a confirmed codec-related limitation. Remaining paths require formal playback verification during MPL-LAB-005 smoke-test execution.

**Scope:** E2E ingest-to-delivery readiness only. No performance, latency, A/V synchronization, concurrency, or stability measurements.
