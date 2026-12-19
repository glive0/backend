(() => {
  if (window.__E2E_COLLECTOR__) return;
  const startWallMs = Date.now();
  const startPerfMs = performance.now();
  const state = {
    startWallMs,
    firstFramePerfMs: null,
    firstFrameMethod: null,
    bufferingEvents: [],
    stallIntervals: [],
    errors: [],
    samples: [],
    g2gSamplesMs: [],
    hlsPairedSamples: [],
    avSyncSamplesMs: [],
    audioActiveTicks: 0,
    audioSilentTicks: 0,
    rVFCAttached: false,
    frameCount: 0,
    pausedIntervals: [],
    webrtcBitratesKbps: [],
  };

  let activePC = null;
  let prevRxBytes = null;
  let prevRxTs = null;
  if (typeof window.RTCPeerConnection === "function") {
    const OrigPC = window.RTCPeerConnection;
    window.RTCPeerConnection = function (...args) {
      const pc = new OrigPC(...args);
      activePC = pc;
      return pc;
    };
    window.RTCPeerConnection.prototype = OrigPC.prototype;
  }

  const MAX_PAIRED_SAMPLES = 2000;
  let bufferingStartPerfMs = null;
  let pauseStartPerfMs = null;
  let lastCurrentTime = -1;
  let lastProgressPerfMs = performance.now();
  let stallStartPerfMs = null;
  let audioCtx = null;
  let analyser = null;
  let freqData = null;
  let lastVisualFlashMs = null;
  let lastAudioBeepMs = null;

  const canvas = document.createElement("canvas");
  canvas.width = 400;
  canvas.height = 32;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });

  function initAudioAnalyser(video) {
    if (analyser || !video) return;
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      audioCtx = new AC();
      const src = audioCtx.createMediaElementSource(video);
      analyser = audioCtx.createAnalyser();
      analyser.fftSize = 256;
      src.connect(analyser);
      analyser.connect(audioCtx.destination);
      freqData = new Uint8Array(analyser.frequencyBinCount);
    } catch (_) {
      analyser = null;
    }
  }

  function decodeMarkerFrame(video) {
    if (!ctx || !video || video.videoWidth < 400 || video.videoHeight < 32) return;
    try {
      ctx.drawImage(video, 0, 0, 400, 32, 0, 0, 400, 32);
      const img = ctx.getImageData(0, 0, 400, 32).data;
      // Check magic header blocks (bits 0..3: 1,0,1,0) at x = 4, 12, 20, 28
      const luma = (bx) => {
        const px = ((16 * 400) + (bx * 8 + 4)) * 4;
        return 0.299 * img[px] + 0.587 * img[px + 1] + 0.114 * img[px + 2];
      };
      if (!(luma(0) > 160 && luma(1) < 95 && luma(2) > 160 && luma(3) < 95)) return;

      let ts = 0n;
      for (let i = 0; i < 44; i++) {
        ts = (ts << 1n) | (luma(4 + i) > 128 ? 1n : 0n);
      }
      const srcMs = Number(ts);
      const nowMs = Date.now();
      const g2g = nowMs - srcMs;
      if (g2g >= 0 && g2g < 60000) {
        state.g2gSamplesMs.push(g2g);
        const hlsEng = window.__MPL_HLS_ENGINE__ || null;
        if (hlsEng && typeof hlsEng.latency === "number" && Number.isFinite(hlsEng.latency)) {
          const hlsLatencyS = Number(hlsEng.latency.toFixed(4));
          const hlsTargetLatencyS = typeof hlsEng.targetLatency === "number" && Number.isFinite(hlsEng.targetLatency)
            ? Number(hlsEng.targetLatency.toFixed(4))
            : null;
          const liveSyncPosS = typeof hlsEng.liveSyncPosition === "number" && Number.isFinite(hlsEng.liveSyncPosition)
            ? Number(hlsEng.liveSyncPosition.toFixed(4))
            : null;
          const currentTimeS = typeof video.currentTime === "number" && Number.isFinite(video.currentTime)
            ? Number(video.currentTime.toFixed(4))
            : null;
          const playbackRate = typeof video.playbackRate === "number" && Number.isFinite(video.playbackRate)
            ? Number(video.playbackRate.toFixed(4))
            : null;
          let forwardBufferS = null;
          if (currentTimeS !== null && video.buffered && video.buffered.length > 0) {
            for (let b = 0; b < video.buffered.length; b++) {
              const bStart = video.buffered.start(b);
              const bEnd = video.buffered.end(b);
              if (currentTimeS >= bStart - 0.1 && currentTimeS <= bEnd + 0.1) {
                forwardBufferS = Number(Math.max(0, bEnd - currentTimeS).toFixed(4));
                break;
              }
            }
            if (forwardBufferS === null) {
              forwardBufferS = Number(Math.max(0, video.buffered.end(0) - currentTimeS).toFixed(4));
            }
          }
          const seekableEndS = video.seekable && video.seekable.length > 0
            ? Number(video.seekable.end(video.seekable.length - 1).toFixed(4))
            : null;
          const hlsMaxLatencyS = typeof hlsEng.maxLatency === "number" && Number.isFinite(hlsEng.maxLatency)
            ? Number(hlsEng.maxLatency.toFixed(4))
            : null;
          const liveEdgeDistS = liveSyncPosS !== null && currentTimeS !== null
            ? Number((liveSyncPosS - currentTimeS).toFixed(4))
            : null;
          state.hlsPairedSamples.push({
            t_ms: Number((performance.now() - startPerfMs).toFixed(1)),
            g2g_ms: g2g,
            hls_latency_s: hlsLatencyS,
            hls_target_latency_s: hlsTargetLatencyS,
            hls_max_latency_s: hlsMaxLatencyS,
            current_time_s: currentTimeS,
            live_sync_pos_s: liveSyncPosS,
            live_edge_distance_s: liveEdgeDistS,
            playback_rate: playbackRate,
            forward_buffer_s: forwardBufferS,
            seekable_end_s: seekableEndS,
            est_upstream_delay_ms: Number((g2g - hlsLatencyS * 1000.0).toFixed(2)),
          });
          if (state.hlsPairedSamples.length > MAX_PAIRED_SAMPLES) {
            state.hlsPairedSamples.shift();
          }
        }
      }
      // Block 48: visual flash sync marker
      if (luma(48) > 160) {
        if (lastVisualFlashMs === null || nowMs - lastVisualFlashMs > 500) {
          lastVisualFlashMs = nowMs;
          if (lastAudioBeepMs !== null && Math.abs(lastVisualFlashMs - lastAudioBeepMs) < 400) {
            state.avSyncSamplesMs.push(lastAudioBeepMs - lastVisualFlashMs);
          }
        }
      }
    } catch (_) {
      // Cross-origin or transient drawImage error
    }
  }

  function attachVideoHooks(video) {
    if (!video || video.__e2eHooked) return;
    video.__e2eHooked = true;
    initAudioAnalyser(video);

    video.addEventListener("waiting", () => {
      if (state.firstFramePerfMs !== null && bufferingStartPerfMs === null) {
        bufferingStartPerfMs = performance.now();
      }
    });

    video.addEventListener("pause", () => {
      if (state.firstFramePerfMs !== null && pauseStartPerfMs === null) {
        pauseStartPerfMs = performance.now();
      }
    });

    video.addEventListener("playing", () => {
      const now = performance.now();
      if (pauseStartPerfMs !== null) {
        state.pausedIntervals.push([pauseStartPerfMs - startPerfMs, now - startPerfMs]);
        pauseStartPerfMs = null;
      }
      video.muted = false;
      video.volume = 1.0;
      if (audioCtx && audioCtx.state === "suspended") {
        audioCtx.resume().catch(() => {});
      }
      if (bufferingStartPerfMs !== null) {
        state.bufferingEvents.push({
          start_ms: bufferingStartPerfMs - startPerfMs,
          end_ms: now - startPerfMs,
          duration_ms: now - bufferingStartPerfMs,
        });
        bufferingStartPerfMs = null;
      }
      if (state.firstFramePerfMs === null && video.videoWidth > 0) {
        state.firstFramePerfMs = now;
        state.firstFrameMethod = "playing_fallback";
      }
    });

    video.addEventListener("error", () => {
      state.errors.push({
        t_ms: performance.now() - startPerfMs,
        message: video.error ? video.error.message : "video_error",
      });
    });

    if (typeof video.requestVideoFrameCallback === "function") {
      state.rVFCAttached = true;
      const onFrame = () => {
        const now = performance.now();
        state.frameCount += 1;
        if (state.firstFramePerfMs === null) {
          state.firstFramePerfMs = now;
          state.firstFrameMethod = "rVFC";
        }
        decodeMarkerFrame(video);
        if (analyser && freqData) {
          analyser.getByteFrequencyData(freqData);
          const peak = Math.max(...freqData);
          if (peak > 80) {
            const nowMs = Date.now();
            if (lastAudioBeepMs === null || nowMs - lastAudioBeepMs > 500) {
              lastAudioBeepMs = nowMs;
              if (lastVisualFlashMs !== null && Math.abs(lastAudioBeepMs - lastVisualFlashMs) < 400) {
                state.avSyncSamplesMs.push(lastAudioBeepMs - lastVisualFlashMs);
              }
            }
          }
        }
        video.requestVideoFrameCallback(onFrame);
      };
      video.requestVideoFrameCallback(onFrame);
    }
  }

  let prevAudioBytes = null;
  setInterval(() => {
    const video = document.querySelector("video");
    if (video) attachVideoHooks(video);
    const now = performance.now();
    const diag = window.__PLAYER_DIAGNOSTICS__ || null;
    const q = video && typeof video.getVideoPlaybackQuality === "function"
      ? video.getVideoPlaybackQuality()
      : null;

    // UX-06: currentTime freeze polling (stall_threshold = 1000ms)
    if (video && state.firstFramePerfMs !== null && !video.paused && bufferingStartPerfMs === null) {
      if (video.currentTime !== lastCurrentTime) {
        if (stallStartPerfMs !== null) {
          state.stallIntervals.push([stallStartPerfMs - startPerfMs, now - startPerfMs]);
          stallStartPerfMs = null;
        }
        lastCurrentTime = video.currentTime;
        lastProgressPerfMs = now;
      } else if (now - lastProgressPerfMs >= 1000 && stallStartPerfMs === null) {
        stallStartPerfMs = lastProgressPerfMs;
      }
    }

    // MQ-07: Audio continuity via Web Audio AnalyserNode or webkitAudioDecodedByteCount
    if (video && state.firstFramePerfMs !== null && !video.paused && video.readyState >= 3) {
      let audioOk = false;
      if (analyser && freqData) {
        analyser.getByteFrequencyData(freqData);
        const avg = freqData.reduce((a, b) => a + b, 0) / freqData.length;
        const peak = Math.max(...freqData);
        if (avg > 1.0 || peak > 80) {
          audioOk = true;
          if (peak > 100) {
            const nowMs = Date.now();
            if (lastAudioBeepMs === null || nowMs - lastAudioBeepMs > 500) {
              lastAudioBeepMs = nowMs;
              if (lastVisualFlashMs !== null && Math.abs(lastAudioBeepMs - lastVisualFlashMs) < 400) {
                state.avSyncSamplesMs.push(lastAudioBeepMs - lastVisualFlashMs);
              }
            }
          }
        }
      }
      const curAudioBytes = typeof video.webkitAudioDecodedByteCount === "number" ? video.webkitAudioDecodedByteCount : null;
      if (curAudioBytes !== null) {
        if (prevAudioBytes !== null && curAudioBytes > prevAudioBytes) audioOk = true;
        prevAudioBytes = curAudioBytes;
      }
      if (audioOk) state.audioActiveTicks += 1;
      else state.audioSilentTicks += 1;
    }

    if (activePC && typeof activePC.getStats === "function") {
      activePC.getStats().then((stats) => {
        stats.forEach((rep) => {
          if (rep.type === "inbound-rtp" && rep.kind === "video" && typeof rep.bytesReceived === "number") {
            const ts = rep.timestamp || performance.now();
            if (prevRxBytes !== null && prevRxTs !== null && ts > prevRxTs && rep.bytesReceived >= prevRxBytes) {
              const kbps = ((rep.bytesReceived - prevRxBytes) * 8.0) / (ts - prevRxTs);
              state.webrtcBitratesKbps.push(Number(kbps.toFixed(2)));
            }
            prevRxBytes = rep.bytesReceived;
            prevRxTs = ts;
          }
        });
      }).catch(() => {});
    }

    state.samples.push({
      t_ms: now - startPerfMs,
      status: diag ? diag.status : null,
      error: diag ? diag.error : null,
      videoWidth: video ? video.videoWidth : 0,
      videoHeight: video ? video.videoHeight : 0,
      paused: video ? video.paused : false,
      currentTime: video ? video.currentTime : 0,
      totalVideoFrames: q ? q.totalVideoFrames : null,
      droppedVideoFrames: q ? q.droppedVideoFrames : null,
      rVFCFrameCount: state.frameCount,
    });
  }, 250);

  window.__E2E_COLLECTOR__ = {
    getReport: () => {
      const totalAudioTicks = state.audioActiveTicks + state.audioSilentTicks;
      const audioContPct = totalAudioTicks > 0 ? (state.audioActiveTicks / totalAudioTicks) * 100.0 : null;
      return {
        startup_time_ms: state.firstFramePerfMs !== null ? state.firstFramePerfMs - startPerfMs : null,
        first_frame_method: state.firstFrameMethod,
        buffering_events: state.bufferingEvents,
        stall_intervals: state.stallIntervals,
        errors: state.errors,
        decode_error_count: state.errors.length,
        g2g_samples_ms: state.g2gSamplesMs,
        g2g_quality: state.g2gSamplesMs.length > 0 ? "direct" : "not_measured",
        av_sync_samples_ms: state.avSyncSamplesMs,
        av_sync_quality: state.avSyncSamplesMs.length > 0 ? "approximate" : "not_measured",
        audio_continuity_pct: audioContPct,
        webrtc_bitrate_kbps: state.webrtcBitratesKbps.length > 0
          ? Number((state.webrtcBitratesKbps.reduce((a, b) => a + b, 0) / state.webrtcBitratesKbps.length).toFixed(2))
          : null,
        paused_intervals: state.pausedIntervals,
        samples: state.samples,
        hls_paired_samples: state.hlsPairedSamples,
        hls_playlist_telemetry: window.__MPL_HLS_TELEMETRY__ || null,
      };
    },
  };
})();
