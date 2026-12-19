const ICE_GATHERING_TIMEOUT_MS = 15_000

export type WhepConnectionState = RTCPeerConnectionState

export interface WhepSession {
  peerConnection: RTCPeerConnection
  close: () => Promise<void>
}

interface IceGatheringPeerConnection extends EventTarget {
  readonly iceGatheringState: RTCIceGatheringState
}

export function validateHttpUrl(value: string): string {
  let url: URL
  try {
    url = new URL(value.trim())
  } catch {
    throw new Error('Enter a complete HTTP or HTTPS URL.')
  }

  if (url.protocol !== 'http:' && url.protocol !== 'https:') {
    throw new Error('The stream URL must use HTTP or HTTPS.')
  }
  if (!url.hostname) {
    throw new Error('The stream URL must include a host name.')
  }

  return url.toString()
}

export function parseIceServersJson(value: string): RTCIceServer[] {
  if (!value.trim()) return []

  let parsed: unknown
  try {
    parsed = JSON.parse(value)
  } catch {
    throw new Error('ICE servers must be valid JSON.')
  }

  if (!Array.isArray(parsed) || !parsed.every(isIceServer)) {
    throw new Error('ICE servers must be a JSON array with a urls string or string array in each entry.')
  }

  return parsed
}

export async function connectWhep(
  endpointValue: string,
  video: HTMLVideoElement,
  iceServers: RTCIceServer[],
  signal: AbortSignal,
): Promise<WhepSession> {
  const endpoint = validateHttpUrl(endpointValue)
  if (signal.aborted) throw new DOMException('WHEP connection was cancelled.', 'AbortError')

  const peerConnection = new RTCPeerConnection({ iceServers })
  let remoteStream: MediaStream | undefined
  let sessionUrl: string | undefined
  let closed = false

  try {
    remoteStream = new MediaStream()
    video.srcObject = remoteStream
    peerConnection.addTransceiver('video', { direction: 'recvonly' })
    peerConnection.addTransceiver('audio', { direction: 'recvonly' })
    peerConnection.addEventListener('track', (event) => {
      const stream = event.streams[0]
      if (stream) video.srcObject = stream
      else remoteStream?.addTrack(event.track)
    })

    const offer = await peerConnection.createOffer()
    await peerConnection.setLocalDescription(offer)
    await waitForIceGatheringComplete(
      peerConnection,
      ICE_GATHERING_TIMEOUT_MS,
      signal,
      iceServers.length === 0 ? 250 : undefined,
    )

    const localSdp = peerConnection.localDescription?.sdp
    if (!localSdp) throw new Error('The browser did not produce a local WebRTC offer.')

    const response = await fetch(endpoint, {
      method: 'POST',
      headers: {
        Accept: 'application/sdp',
        'Content-Type': 'application/sdp',
      },
      body: localSdp,
      signal,
    })
    if (!response.ok) {
      throw new Error(`The WHEP server returned HTTP ${response.status} ${response.statusText}.`)
    }

    const location = response.headers.get('Location')
    if (!location) throw new Error('The WHEP server response did not include a session Location header.')
    sessionUrl = new URL(location, endpoint).toString()

    const answerSdp = await response.text()
    if (!answerSdp.trim()) throw new Error('The WHEP server returned an empty SDP answer.')

    await peerConnection.setRemoteDescription({ type: 'answer', sdp: answerSdp })
    return {
      peerConnection,
      close: async () => {
        if (closed) return
        closed = true
        peerConnection.close()
        video.pause()
        video.srcObject = null
        if (sessionUrl) await deleteWhepSession(sessionUrl)
      },
    }
  } catch (error) {
    peerConnection.close()
    video.pause()
    video.srcObject = null
    if (sessionUrl) {
      try {
        await deleteWhepSession(sessionUrl)
      } catch (cleanupError) {
        throw new AggregateError(
          [error, cleanupError],
          `WHEP setup failed and its server session could not be deleted: ${errorMessage(cleanupError)}`,
        )
      }
    }
    throw error
  }
}

export function waitForIceGatheringComplete(
  peerConnection: IceGatheringPeerConnection,
  timeoutMs: number,
  signal: AbortSignal,
  settleAfterCandidateMs?: number,
): Promise<void> {
  if (peerConnection.iceGatheringState === 'complete') return Promise.resolve()

  return new Promise((resolve, reject) => {
    let settleTimer: ReturnType<typeof setTimeout> | undefined
    const finish = (error?: Error) => {
      clearTimeout(timeout)
      if (settleTimer !== undefined) clearTimeout(settleTimer)
      peerConnection.removeEventListener('icegatheringstatechange', onGatheringStateChange)
      peerConnection.removeEventListener('icecandidate', onIceCandidate)
      signal.removeEventListener('abort', onAbort)
      if (error) reject(error)
      else resolve()
    }
    const onGatheringStateChange = () => {
      if (peerConnection.iceGatheringState === 'complete') finish()
    }
    const onIceCandidate = (event: Event) => {
      if (settleAfterCandidateMs === undefined || settleTimer !== undefined) return
      const candidate = (event as RTCPeerConnectionIceEvent).candidate
      if (candidate) {
        settleTimer = setTimeout(() => finish(), settleAfterCandidateMs)
      }
    }
    const onAbort = () => finish(new DOMException('WHEP connection was cancelled.', 'AbortError'))
    const timeout = setTimeout(
      () => finish(new Error('Timed out while gathering WebRTC ICE candidates.')),
      timeoutMs,
    )

    peerConnection.addEventListener('icegatheringstatechange', onGatheringStateChange)
    peerConnection.addEventListener('icecandidate', onIceCandidate)
    signal.addEventListener('abort', onAbort, { once: true })
    if (signal.aborted) onAbort()
  })
}

async function deleteWhepSession(sessionUrl: string): Promise<void> {
  const response = await fetch(sessionUrl, {
    method: 'DELETE',
    headers: { Accept: 'application/sdp' },
    keepalive: true,
  })
  if (!response.ok && response.status !== 404 && response.status !== 410) {
    throw new Error(`The WHEP session cleanup returned HTTP ${response.status} ${response.statusText}.`)
  }
}

function isIceServer(value: unknown): value is RTCIceServer {
  if (typeof value !== 'object' || value === null || !('urls' in value)) return false
  const urls = value.urls
  if (!(typeof urls === 'string' || (Array.isArray(urls) && urls.every((url) => typeof url === 'string')))) {
    return false
  }
  if ('username' in value && typeof value.username !== 'string') return false
  if ('credential' in value && typeof value.credential !== 'string') return false
  if ('credentialType' in value && value.credentialType !== 'password' && value.credentialType !== 'oauth') return false
  return true
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : 'Unknown error'
}
