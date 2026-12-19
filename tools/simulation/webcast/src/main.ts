import { WHIPClient } from '@eyevinn/whip-web-client'

type WebcastStatus = 'idle' | 'connecting' | 'live' | 'stopped' | 'error'

declare global {
  interface Window {
    __WEBCAST_STATE__?: {
      status: WebcastStatus
      whipUrl: string
      error: string | null
      trackSettings: MediaTrackSettings | null
    }
  }
}

const statusEl = document.getElementById('status') as HTMLSpanElement
const pathInput = document.getElementById('whip-path') as HTMLInputElement
const startBtn = document.getElementById('start') as HTMLButtonElement
const stopBtn = document.getElementById('stop') as HTMLButtonElement
const infoEl = document.getElementById('info') as HTMLDivElement
const videoEl = document.getElementById('preview') as HTMLVideoElement

let client: WHIPClient | null = null
let stream: MediaStream | null = null

function setStatus(status: WebcastStatus, whipUrl = '', error: string | null = null, trackSettings: MediaTrackSettings | null = null) {
  statusEl.textContent = status
  statusEl.className = `status ${status}`
  window.__WEBCAST_STATE__ = { status, whipUrl, error, trackSettings }
  if (error) {
    infoEl.textContent = `Error: ${error}`
  }
}

function createH264PreferredPeerConnection(configuration: RTCConfiguration): RTCPeerConnection {
  const pc = new RTCPeerConnection(configuration)
  const origCreateOffer = pc.createOffer.bind(pc)
  pc.createOffer = (async (options?: RTCOfferOptions) => {
    const caps = RTCRtpSender.getCapabilities?.('video')
    if (caps?.codecs?.length) {
      const h264 = caps.codecs.filter((c) => c.mimeType.toLowerCase() === 'video/h264')
      const others = caps.codecs.filter((c) => c.mimeType.toLowerCase() !== 'video/h264')
      if (h264.length > 0) {
        const preferred = [...h264, ...others]
        for (const t of pc.getTransceivers()) {
          if (t.sender?.track?.kind === 'video' || t.receiver?.track?.kind === 'video') {
            try {
              t.setCodecPreferences(preferred)
            } catch {
              // ignore if browser rejects subset
            }
          }
        }
      }
    }
    return origCreateOffer(options)
  }) as RTCPeerConnection['createOffer']
  return pc
}

async function startBroadcast() {
  const params = new URLSearchParams(window.location.search)
  const rawPath = pathInput.value.trim().replace(/^\/+|\/whip$/g, '')
  const width = Number(params.get('width') || '1280')
  const height = Number(params.get('height') || '720')
  const fps = Number(params.get('fps') || '30')
  const whipUrl = `${window.location.origin}/whip-proxy/${rawPath}/whip`

  startBtn.disabled = true
  setStatus('connecting', whipUrl)

  try {
    stream = await navigator.mediaDevices.getUserMedia({
      video: { width: { ideal: width }, height: { ideal: height }, frameRate: { ideal: fps } },
      audio: true,
    })
    videoEl.srcObject = stream
    const vTrack = stream.getVideoTracks()[0]
    const settings = vTrack ? vTrack.getSettings() : null

    client = new WHIPClient({
      endpoint: whipUrl,
      opts: { debug: params.get('debug') === '1' },
      peerConnectionFactory: createH264PreferredPeerConnection,
    })
    await client.ingest(stream)

    stopBtn.disabled = false
    infoEl.textContent = `Publishing ${settings?.width ?? width}x${settings?.height ?? height}@${Math.round(settings?.frameRate ?? fps)}fps -> ${rawPath}/whip`
    setStatus('live', whipUrl, null, settings)
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err)
    startBtn.disabled = false
    stopBtn.disabled = true
    setStatus('error', whipUrl, msg)
  }
}

async function stopBroadcast() {
  stopBtn.disabled = true
  try {
    await client?.destroy()
  } catch {
    // ignore cleanup errors
  }
  client = null
  stream?.getTracks().forEach((t) => t.stop())
  stream = null
  videoEl.srcObject = null
  startBtn.disabled = false
  infoEl.textContent = 'Stopped.'
  setStatus('stopped')
}

startBtn.addEventListener('click', () => {
  void startBroadcast()
})

stopBtn.addEventListener('click', () => {
  void stopBroadcast()
})

window.addEventListener('DOMContentLoaded', () => {
  const params = new URLSearchParams(window.location.search)
  const pathParam = params.get('path')
  if (pathParam) pathInput.value = pathParam
  setStatus('idle')
  if (params.get('autostart') === '1') {
    void startBroadcast()
  }
})
