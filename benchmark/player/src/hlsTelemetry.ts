import Hls, { type ErrorData, type HlsConfig, type LevelUpdatedData } from 'hls.js'

export interface HlsFragLoadError {
  t_ms: number
  details: string
  http_status: number | null
  fatal: boolean
}

export interface HlsRecoveryEvent {
  t_ms: number
  type: string
}

export interface HlsPlaylistTelemetry {
  current_segment_count: number
  cumulative_fragment_count: number
  observed_fragment_durations_s: number[]
  frag_load_errors: HlsFragLoadError[]
  frag_load_error_count: number
  recovery_events: HlsRecoveryEvent[]
  recovery_event_count: number
}

const MAX_OBSERVED_FRAGMENTS = 60
const MAX_ERROR_LOG = 50

export function createEmptyHlsPlaylistTelemetry(): HlsPlaylistTelemetry {
  return {
    current_segment_count: 0,
    cumulative_fragment_count: 0,
    observed_fragment_durations_s: [],
    frag_load_errors: [],
    frag_load_error_count: 0,
    recovery_events: [],
    recovery_event_count: 0,
  }
}

function parseBoundedInt(raw: string | null, min: number, max: number): number | undefined {
  if (raw === null || raw.trim() === '') return undefined
  if (!/^-?\d+$/.test(raw.trim())) return undefined
  const parsed = Number.parseInt(raw.trim(), 10)
  if (!Number.isFinite(parsed) || parsed < min || parsed > max) return undefined
  return parsed
}

function parseBoundedFloat(raw: string | null, min: number, max: number): number | undefined {
  if (raw === null || raw.trim() === '') return undefined
  const parsed = Number(raw.trim())
  if (!Number.isFinite(parsed) || parsed < min || parsed > max) return undefined
  return parsed
}

/**
 * Parse and validate optional HLS.js latency parameters from URL query string.
 * Returns undefined when no valid overrides are supplied so HLS.js defaults are preserved.
 */
export function parseHlsJsLatencyParams(search: string): Partial<HlsConfig> | undefined {
  const params = new URLSearchParams(search)
  const syncCount = parseBoundedInt(params.get('liveSyncDurationCount'), 1, 10)
  const maxLatencyCount = parseBoundedInt(params.get('liveMaxLatencyDurationCount'), 2, 20)
  const maxPlaybackRate = parseBoundedFloat(params.get('maxLiveSyncPlaybackRate'), 1.0, 2.0)

  const config: Partial<HlsConfig> = {}
  if (syncCount !== undefined) {
    config.liveSyncDurationCount = syncCount
  }
  if (maxLatencyCount !== undefined) {
    if (syncCount === undefined || maxLatencyCount > syncCount) {
      config.liveMaxLatencyDurationCount = maxLatencyCount
    }
  }
  if (maxPlaybackRate !== undefined) {
    config.maxLiveSyncPlaybackRate = maxPlaybackRate
  }

  return Object.keys(config).length > 0 ? config : undefined
}

export interface HlsEngineLike {
  on: (event: string, listener: (...args: any[]) => void) => void
  off: (event: string, listener: (...args: any[]) => void) => void
  latency?: number
  targetLatency?: number | null
  liveSyncPosition?: number | null
}

/**
 * Attach bounded LEVEL_UPDATED and ERROR listeners to an HLS.js engine instance.
 * Returns a detach callback that removes both listeners cleanly.
 */
export function attachHlsTelemetry(
  engine: HlsEngineLike,
  telemetry: HlsPlaylistTelemetry,
  nowMs: () => number = () => performance.now(),
): () => void {
  let lastSeenEdgeSn = -1

  const onLevelUpdated = (_event: string, data: LevelUpdatedData) => {
    const fragments = data?.details?.fragments
    if (!Array.isArray(fragments)) return
    telemetry.current_segment_count = fragments.length
    for (const frag of fragments) {
      if (typeof frag.sn === 'number' && frag.sn > lastSeenEdgeSn) {
        lastSeenEdgeSn = frag.sn
        telemetry.cumulative_fragment_count += 1
        if (typeof frag.duration === 'number' && Number.isFinite(frag.duration)) {
          telemetry.observed_fragment_durations_s.push(Number(frag.duration.toFixed(3)))
          if (telemetry.observed_fragment_durations_s.length > MAX_OBSERVED_FRAGMENTS) {
            telemetry.observed_fragment_durations_s.shift()
          }
        }
      }
    }
  }

  const onError = (_event: string, data: ErrorData) => {
    const details = String(data?.details ?? 'unknown')
    const tMs = Number(nowMs().toFixed(1))
    if (details === Hls.ErrorDetails.FRAG_LOAD_ERROR || details === Hls.ErrorDetails.FRAG_LOAD_TIMEOUT) {
      const status = typeof data?.response?.code === 'number' ? data.response.code : null
      telemetry.frag_load_error_count += 1
      telemetry.frag_load_errors.push({
        t_ms: tMs,
        details,
        http_status: status,
        fatal: Boolean(data?.fatal),
      })
      if (telemetry.frag_load_errors.length > MAX_ERROR_LOG) {
        telemetry.frag_load_errors.shift()
      }
    }
    if (data?.fatal && (data?.type === Hls.ErrorTypes.NETWORK_ERROR || data?.type === Hls.ErrorTypes.MEDIA_ERROR)) {
      telemetry.recovery_event_count += 1
      telemetry.recovery_events.push({
        t_ms: tMs,
        type: String(data.type),
      })
      if (telemetry.recovery_events.length > MAX_ERROR_LOG) {
        telemetry.recovery_events.shift()
      }
    }
  }

  engine.on(Hls.Events.LEVEL_UPDATED, onLevelUpdated)
  engine.on(Hls.Events.ERROR, onError)

  return () => {
    engine.off(Hls.Events.LEVEL_UPDATED, onLevelUpdated)
    engine.off(Hls.Events.ERROR, onError)
  }
}
