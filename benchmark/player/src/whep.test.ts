import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { formatTime } from './mediaDiagnostics'
import { connectWhep, parseIceServersJson, validateHttpUrl, waitForIceGatheringComplete } from './whep'

class MockPeerConnection extends EventTarget {
  static instances: MockPeerConnection[] = []
  iceGatheringState: RTCIceGatheringState = 'complete'
  connectionState: RTCPeerConnectionState = 'new'
  localDescription: RTCSessionDescriptionInit | null = null
  addTransceiver = vi.fn()
  createOffer = vi.fn(async () => ({ type: 'offer' as const, sdp: 'v=0\r\n' }))
  setLocalDescription = vi.fn(async (description: RTCSessionDescriptionInit) => {
    this.localDescription = description
  })
  setRemoteDescription = vi.fn(async () => {})
  close = vi.fn()

  constructor() {
    super()
    MockPeerConnection.instances.push(this)
  }
}

class MockMediaStream {
  addTrack = vi.fn()
}

function createVideoElement(): HTMLVideoElement {
  const video = document.createElement('video')
  Object.defineProperty(video, 'srcObject', { value: null, writable: true })
  vi.spyOn(video, 'pause').mockImplementation(() => {})
  return video
}

beforeEach(() => {
  MockPeerConnection.instances = []
  vi.stubGlobal('RTCPeerConnection', MockPeerConnection)
  vi.stubGlobal('MediaStream', MockMediaStream)
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('validateHttpUrl', () => {
  it('normalizes valid HTTP and HTTPS source URLs', () => {
    expect(validateHttpUrl(' https://media.example/live.m3u8 ')).toBe('https://media.example/live.m3u8')
    expect(validateHttpUrl('http://localhost:1985/rtc/v1/whep/')).toBe('http://localhost:1985/rtc/v1/whep/')
  })

  it('rejects unsupported and incomplete URLs', () => {
    expect(() => validateHttpUrl('')).toThrow('Enter a complete HTTP or HTTPS URL.')
    expect(() => validateHttpUrl('rtmp://media.example/live')).toThrow('The stream URL must use HTTP or HTTPS.')
  })
})

describe('parseIceServersJson', () => {
  it('accepts empty input and a valid server list', () => {
    expect(parseIceServersJson('')).toEqual([])
    expect(parseIceServersJson('[{"urls":["stun:stun.example:3478"]}]')).toEqual([
      { urls: ['stun:stun.example:3478'] },
    ])
  })

  it('rejects invalid JSON and malformed ICE server entries', () => {
    expect(() => parseIceServersJson('{')).toThrow('ICE servers must be valid JSON.')
    expect(() => parseIceServersJson('[{"urls":42}]')).toThrow('ICE servers must be a JSON array')
  })
})

describe('formatTime', () => {
  it('formats finite, hour-long, and live durations', () => {
    expect(formatTime(65)).toBe('1:05')
    expect(formatTime(3661)).toBe('1:01:01')
    expect(formatTime(Number.POSITIVE_INFINITY)).toBe('LIVE')
    expect(formatTime(Number.NaN)).toBe('N/A')
  })
})

describe('waitForIceGatheringComplete', () => {
  it('resolves when ICE gathering reaches complete', async () => {
    const peerConnection = new MockPeerConnection()
    peerConnection.iceGatheringState = 'gathering'
    const result = waitForIceGatheringComplete(peerConnection, 1000, new AbortController().signal)

    peerConnection.iceGatheringState = 'complete'
    peerConnection.dispatchEvent(new Event('icegatheringstatechange'))

    await expect(result).resolves.toBeUndefined()
  })

  it('rejects when the connection is aborted while gathering', async () => {
    const peerConnection = new MockPeerConnection()
    peerConnection.iceGatheringState = 'gathering'
    const controller = new AbortController()
    const result = waitForIceGatheringComplete(peerConnection, 1000, controller.signal)
    controller.abort()

    await expect(result).rejects.toThrow('WHEP connection was cancelled.')
  })
})

describe('connectWhep', () => {
  it('posts the offer, applies the answer, and deletes the session on close', async () => {
    const video = createVideoElement()
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(new Response('v=0\r\n', {
        status: 201,
        headers: { Location: '/rtc/v1/whep/session/abc' },
      }))
      .mockResolvedValueOnce(new Response(null, { status: 204 }))
    vi.stubGlobal('fetch', fetchMock)

    const session = await connectWhep(
      'https://srs.example.com/rtc/v1/whep/?app=live&stream=demo',
      video,
      [],
      new AbortController().signal,
    )
    const peerConnection = MockPeerConnection.instances[0]

    expect(fetchMock).toHaveBeenNthCalledWith(1, 'https://srs.example.com/rtc/v1/whep/?app=live&stream=demo', expect.objectContaining({
      method: 'POST',
      headers: { Accept: 'application/sdp', 'Content-Type': 'application/sdp' },
      body: 'v=0\r\n',
    }))
    expect(peerConnection.setRemoteDescription).toHaveBeenCalledWith({ type: 'answer', sdp: 'v=0\r\n' })

    await session.close()

    expect(fetchMock).toHaveBeenNthCalledWith(2, 'https://srs.example.com/rtc/v1/whep/session/abc', expect.objectContaining({
      method: 'DELETE',
    }))
    expect(peerConnection.close).toHaveBeenCalledOnce()
    expect(video.srcObject).toBeNull()
  })

  it('closes the peer and reports an HTTP failure', async () => {
    const video = createVideoElement()
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('unavailable', {
      status: 503,
      statusText: 'Unavailable',
    })))

    await expect(connectWhep(
      'https://srs.example.com/rtc/v1/whep/?app=live&stream=demo',
      video,
      [],
      new AbortController().signal,
    )).rejects.toThrow('HTTP 503 Unavailable')

    expect(MockPeerConnection.instances[0].close).toHaveBeenCalledOnce()
    expect(video.srcObject).toBeNull()
  })
})
