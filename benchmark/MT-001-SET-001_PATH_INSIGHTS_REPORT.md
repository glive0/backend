# MT-001-SET-001 — Nine-Path Benchmark Insights Report

**Source Database:** MongoDB Atlas (`e2e_metrics`)  
**Master Tracker / Benchmark Set:** `MT-001` / `MT-001-SET-001`  
**Scope:** `359` runs across `9` registered pipeline paths (`8,257` metric observations, `1,018` active insights, `130` analysis reports)

---

## Path-by-Path Metrics & Insights

| Path | Startup Time (`UX-01`, ms) | G2G Latency (`UX-03`, ms) | A/V Sync (`UX-11`, ms) | Control Latency (`UX-13`, ms) | Startup Success (`UX-02`, %) | Stability (`UX-08`, %) | Recovery (`UX-10` / `UX-09`) | Concurrent Failures (`UX-16` invalid) | Rendered FPS (`MQ-02`) | Frame Drop Rate (`MQ-04`, %) | Delivered Bitrate (`MQ-03`, kbps) | Audio Continuity (`MQ-07`, %) | Pareto / Sweet-Spot Config (`INS-16`) | Primary Bottleneck | Best Fit Use Case |
|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---|---|---|
| `rtmp_hls` | 3,299.46 | 5,583.32 | +2.40 | 58.64 | 100.0 | 100.0 | 100.0% / 1,665.01 ms | 0 | 27.14 | 5.55 | 3,613.33 | 100.0 | `VAR-09 60s` (`UX-03: 4,789 ms`, `26.26 fps`) / `VAR-13 44100_stereo` (`29.57 fps`) | `1080p` startup (`4,868 ms`) & `60 fps` drops (`21.32%`) | Default high-reliability, lowest-latency HLS |
| `rtmps_hls` | 3,462.35 | 5,734.20 | +2.86 | 43.04 | 100.0 | 100.0 | 100.0% / 1,701.99 ms | 0 | 26.73 | 6.22 | 3,613.33 | 99.79 | `VAR-04 500` (`UX-01: 3,232 ms`, `UX-03: 5,115 ms`, `26.92 fps`) | `1080p` & `60 fps` frame drops; `+163 ms` TLS startup delta | Encrypted ingest with near-zero TLS penalty |
| `srt_hls` | 3,996.52 | 11,116.75 | -10.32 | 47.66 | 97.5 | 99.46 | 100.0% / 1,681.47 ms | 25 | 24.62 | 8.79 | 3,484.80 | 99.84 | `VAR-04 6000` (`UX-03: 9,958 ms`, `22.77 fps`) | Concurrent Chrome MSE `PIPELINE_ERROR_DECODE` (`UX-16`) & ~11.1 s G2G | Lossy-WAN contribution when single-viewer HLS suffices |
| `rtsp_hls` | 4,078.81 | 11,444.99 | +5.64 | 80.83 | 100.0 | 99.95 | 100.0% / 1,672.86 ms | 0 | 24.92 | 6.64 | 3,554.19 | 99.60 | `VAR-12 2500` (`UX-01: 3,733 ms`, `UX-03: 9,919 ms`, `28.49 fps`) | MediaMTX→SRS relay doubles G2G latency (~11.4 s) | Camera / RTSP gateway feeds to HLS |
| `rtsps_hls` | 3,537.04 | 10,978.63 | +12.16 | 41.26 | 100.0 | 99.70 | 100.0% / 1,665.55 ms | 0 | 25.49 | 4.76 | 3,564.42 | 99.52 | `VAR-11 cbr_bf0` (`UX-01: 3,317 ms`, `UX-03: 9,628 ms`, `29.05 fps`) | Relay hop adds ~5.4 s G2G vs direct SRS | Encrypted RTSP camera/gateway feeds to HLS |
| `whip_hls` | 4,721.04 | 12,238.29 | +2.12 | 172.84 | 85.37 | 99.29 | 95.12% / 1,733.43 ms | 10 | 23.95 | 8.75 | 3,433.78 | 99.76 | `VAR-12 1000` (`UX-01: 4,727 ms`, `UX-03: 10,163 ms`, `28.25 fps`) | Multi-hop Opus→AAC bridge startup (`85.4%` `UX-02`) & `12.2 s` G2G | WebRTC browser ingest needing broad HLS playback |
| `whip_whep` | 4,739.85 | 434.12 | N/M | 93.05 | 94.87 | 100.0 | 0.0% / N/M | 4 | 20.81 | 11.13 | 3,602.71 | 0.0 | `VAR-13 44100_stereo` (`UX-01: 4,493 ms`, `UX-03: 322 ms`, `21.32 fps`) | Zero auto-recovery on publisher drop (`UX-10: 0%`) & `11.1%` frame drops | Sub-second interactive / ultra-low-latency streaming |
| `path_e_hls` | 5,847.70 | 11,913.14 | +3.36 | 152.76 | 75.0 | 98.65 | 100.0% / 1,697.86 ms | 11 | 22.98 | 10.35 | 3,466.50 | 98.67 | `VAR-06 128` (`UX-01: 5,917 ms`, `UX-03: 8,406 ms`, `21.84 fps`) | Dual-delivery Opus→AAC bridge startup (`75.0%` `UX-02`, `5.85 s`) | HLS recording/scale-out leg of dual WHIP pipeline |
| `path_e_whep` | 5,901.11 | 490.87 | N/M | 278.34 | 94.87 | 100.0 | 0.0% / N/M | 7 | 17.49 | 14.83 | 3,409.86 | 0.0 | `VAR-07 1` (`UX-01: 6,039 ms`, `UX-03: 354 ms`, `17.49 fps`) | Highest drop rate (`14.83%`), slow control (`278 ms`), `0%` auto-recovery | Sub-second monitoring/interactive leg of dual WHIP pipeline |

---

## Notes on Metric Semantics
- **Values shown** are arithmetic means over all `status = "ok"` observations for each path in `MT-001-SET-001`.
- **`N/M` (`not_measured`):** Metric is applicable, but insufficient raw evidence was captured in the stage (e.g., `UX-11` / `UX-09` on WHEP paths).
- **`invalid` (`UX-16`):** Stage 5 concurrent 2-viewer runs where `viewers_started == 0` (clean error-free startup failed on both viewers).
- **`UX-12` (`Network Adaptability`):** `not_applicable` (`N/A`) on `whip_whep` and `path_e_whep` because WebRTC/UDP does not traverse the Stage 6 HTTP throttling proxy.
