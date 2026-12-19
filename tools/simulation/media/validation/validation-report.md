# Media Validation Report

- **Date:** 2026-12-07
- **Canonical Fixtures (`Media-01`, `Media-02`):** Metadata and SHA-256 checksums preserved from `D:\OpalLive\MediaPipelineLayer\media` (`VERIFIED` in reference; local `.mkv` binaries not copied into `benchmark/media`).
- **Downloaded & Probed External Assets (`VERIFIED` via `ffprobe` + SHA-256):**

| ID | Video | Resolution | FPS | Bitrate | B-frames | Audio | Duration | Size (bytes) | SHA-256 | Status |
|---|---|---|---|---|---|---|---|---|---|---|
| `ext-360p30` | h264 (High) | 640x360 | 30/1 CFR | 301.6 kbps | 2 | aac 48000 Hz 2ch | 1800s | 29,890,124 | `4c601ae81a13ad91792e478a04fb7479abb56e9e23d7a6766393a437ef1c7441` | `VERIFIED` |
| `ext-480p30` | h264 (High) | 854x480 | 30/1 CFR | 401.4 kbps | 2 | aac 48000 Hz 2ch | 1800s | 30,139,639 | `a2c7caab0a76a1e7a3cb8e5952327c2640cea572fe417e97e75e4657c5de209a` | `VERIFIED` |
| `ext-1080p30` | h264 (High) | 1920x1080 | 30/1 CFR | 964.5 kbps | 2 | aac 48000 Hz 2ch | 1800s | 31,546,672 | `1ab7dbc63445e646d0790632457b1124d8956252d207326890e20c26892a34b7` | `VERIFIED` |
| `ext-1080p60` | h264 (High) | 1920x1080 | 60/1 CFR | 4547.9 kbps | 2 | aac 48000 Hz 2ch | 10s | 5,862,694 | `d0153d3ae8cc8d4ae220ba740d8d7dd65b543dc2806a13a7de3bed9465664a24` | `VERIFIED` |
| `ext-bbb-1080p30` | h264 (High) | 1920x1080 | 30/1 CFR | 2998.7 kbps | 2 | mp3 48000 Hz 2ch | 634.6s | 276,134,947 | `ae51005850b0ff757fe60c3dd7a12d754d3cd2397d87d939b55235e457f97658` | `VERIFIED` |
| `ext-qable-360p-10s` | h264 (High) | 640x360 | 30/1 CFR | 846.1 kbps | 2 | aac 48000 Hz 1ch | 10s | 1,093,987 | `e6393740930760b255324721bbad2b0d377a1a0c33e397bc0fcc1303acb1671a` | `VERIFIED` |
| `ext-qable-720p-10s` | h264 (High) | 1280x720 | 30/1 CFR | 1432.4 kbps | 2 | aac 48000 Hz 1ch | 10s | 1,824,398 | `13410267712d5c139444fb08f3bd353ec26bb2259ab3d688a7e0fb2e159dbba1` | `VERIFIED` |
| `ext-qable-1080p-10s` | h264 (High) | 1920x1080 | 30/1 CFR | 2579.7 kbps | 2 | aac 48000 Hz 1ch | 10s | 3,258,311 | `84c15f4c8f6f67d434f583ead7074ce0f0cfb249fc76580907eabe9599ae3014` | `VERIFIED` |
