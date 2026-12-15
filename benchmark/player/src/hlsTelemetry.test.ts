import Hls from 'hls.js'
import { describe, expect, it, vi } from 'vitest'
import {
  attachHlsTelemetry,
  createEmptyHlsPlaylistTelemetry,
  parseHlsJsLatencyParams,
  type HlsEngineLike,
} from './hlsTelemetry'

describe('parseHlsJsLatencyParams', () => {
  it('returns undefined when no params are present so defaults remain untouched', () => {
    expect(parseHlsJsLatencyParams('')).toBeUndefined()
    expect(parseHlsJsLatencyParams('?protocol=hls&url=http://127.0.0.1:8080/live/s.m3u8')).toBeUndefined()
  })

  it('rejects invalid, NaN, or out-of-range values', () => {
    expect(parseHlsJsLatencyParams('?liveSyncDurationCount=abc')).toBeUndefined()
    expect(parseHlsJsLatencyParams('?liveSyncDurationCount=0')).toBeUndefined()
    expect(parseHlsJsLatencyParams('?liveSyncDurationCount=2.5')).toBeUndefined()
    expect(parseHlsJsLatencyParams('?liveMaxLatencyDurationCount=99')).toBeUndefined()
    expect(parseHlsJsLatencyParams('?maxLiveSyncPlaybackRate=0.5')).toBeUndefined()
    expect(parseHlsJsLatencyParams('?maxLiveSyncPlaybackRate=3.0')).toBeUndefined()
  })

  it('accepts valid params and enforces liveMaxLatencyDurationCount > liveSyncDurationCount', () => {
    expect(parseHlsJsLatencyParams('?liveSyncDurationCount=2&liveMaxLatencyDurationCount=4&maxLiveSyncPlaybackRate=1.05')).toEqual({
      liveSyncDurationCount: 2,
      liveMaxLatencyDurationCount: 4,
      maxLiveSyncPlaybackRate: 1.05,
    })
    expect(parseHlsJsLatencyParams('?liveSyncDurationCount=3&liveMaxLatencyDurationCount=3')).toEqual({
      liveSyncDurationCount: 3,
    })
  })
})

describe('attachHlsTelemetry', () => {
  function createMockEngine(): HlsEngineLike & { emit: (event: string, data: unknown) => void; listenerCount: (event: string) => number } {
    const handlers = new Map<string, Set<(...args: any[]) => void>>()
    return {
      on(event, fn) {
        if (!handlers.has(event)) handlers.set(event, new Set())
        handlers.get(event)!.add(fn)
      },
      off(event, fn) {
        handlers.get(event)?.delete(fn)
      },
      emit(event, data) {
        for (const fn of handlers.get(event) ?? []) fn(event, data)
      },
      listenerCount(event) {
        return handlers.get(event)?.size ?? 0
      },
    }
  }

  it('attaches and detaches cleanly without leaving duplicate listeners', () => {
    const engine = createMockEngine()
    const telemetry = createEmptyHlsPlaylistTelemetry()
    const detach = attachHlsTelemetry(engine, telemetry, () => 100)

    expect(engine.listenerCount(Hls.Events.LEVEL_UPDATED)).toBe(1)
    expect(engine.listenerCount(Hls.Events.ERROR)).toBe(1)

    engine.emit(Hls.Events.LEVEL_UPDATED, {
      details: { fragments: [{ sn: 1, duration: 2.0 }, { sn: 2, duration: 2.01 }] },
    })
    expect(telemetry.current_segment_count).toBe(2)
    expect(telemetry.cumulative_fragment_count).toBe(2)
    expect(telemetry.observed_fragment_durations_s).toEqual([2, 2.01])

    detach()
    expect(engine.listenerCount(Hls.Events.LEVEL_UPDATED)).toBe(0)
    expect(engine.listenerCount(Hls.Events.ERROR)).toBe(0)

    // Re-attaching after reconnect creates fresh 1-listener bindings
    const telemetry2 = createEmptyHlsPlaylistTelemetry()
    const detach2 = attachHlsTelemetry(engine, telemetry2, vi.fn(() => 200))
    expect(engine.listenerCount(Hls.Events.LEVEL_UPDATED)).toBe(1)
    expect(engine.listenerCount(Hls.Events.ERROR)).toBe(1)
    detach2()
  })

  it('bounds observed durations and error logs while preserving cumulative counts', () => {
    const engine = createMockEngine()
    const telemetry = createEmptyHlsPlaylistTelemetry()
    const detach = attachHlsTelemetry(engine, telemetry, () => 500)

    const frags = Array.from({ length: 75 }, (_, i) => ({ sn: i + 1, duration: 1.0 }))
    engine.emit(Hls.Events.LEVEL_UPDATED, { details: { fragments: frags } })
    expect(telemetry.cumulative_fragment_count).toBe(75)
    expect(telemetry.observed_fragment_durations_s).toHaveLength(60)

    for (let i = 0; i < 60; i++) {
      engine.emit(Hls.Events.ERROR, {
        details: Hls.ErrorDetails.FRAG_LOAD_ERROR,
        response: { code: 404 },
        fatal: false,
      })
    }
    expect(telemetry.frag_load_error_count).toBe(60)
    expect(telemetry.frag_load_errors).toHaveLength(50)
    detach()
  })
})
