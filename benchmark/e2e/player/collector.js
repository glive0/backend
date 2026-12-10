(() => {
  if (window.__E2E_COLLECTOR__) return;
  const startWallMs = Date.now();
  const startPerfMs = performance.now();
  const state = {
    startWallMs,
    firstFramePerfMs: null,
    firstFrameMethod: null,
    bufferingEvents: [],
    samples: [],
    errors: [],
    rVFCAttached: false,
    frameCount: 0,
  };

  let bufferingStartPerfMs = null;

  function attachVideoHooks(video) {
    if (!video || video.__e2eHooked) return;
    video.__e2eHooked = true;

    video.addEventListener("waiting", () => {
      if (state.firstFramePerfMs !== null && bufferingStartPerfMs === null) {
        bufferingStartPerfMs = performance.now();
      }
    });

    video.addEventListener("playing", () => {
      const now = performance.now();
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
        video.requestVideoFrameCallback(onFrame);
      };
      video.requestVideoFrameCallback(onFrame);
    }
  }

  setInterval(() => {
    const video = document.querySelector("video");
    if (video) attachVideoHooks(video);
    const diag = window.__PLAYER_DIAGNOSTICS__ || null;
    const q = video && typeof video.getVideoPlaybackQuality === "function"
      ? video.getVideoPlaybackQuality()
      : null;
    state.samples.push({
      t_ms: performance.now() - startPerfMs,
      status: diag ? diag.status : null,
      error: diag ? diag.error : null,
      videoWidth: video ? video.videoWidth : 0,
      videoHeight: video ? video.videoHeight : 0,
      totalVideoFrames: q ? q.totalVideoFrames : null,
      droppedVideoFrames: q ? q.droppedVideoFrames : null,
      rVFCFrameCount: state.frameCount,
    });
  }, 500);

  window.__E2E_COLLECTOR__ = {
    getReport: () => ({
      startup_time_ms: state.firstFramePerfMs !== null ? state.firstFramePerfMs - startPerfMs : null,
      first_frame_method: state.firstFrameMethod,
      buffering_events: state.bufferingEvents,
      errors: state.errors,
      samples: state.samples,
    }),
  };
})();
