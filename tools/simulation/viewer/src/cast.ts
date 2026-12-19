const DEFAULT_MEDIA_RECEIVER_APP_ID = 'CC1AD845'

interface CastFramework {
  CastContext: {
    getInstance(): {
      setOptions(options: { receiverApplicationId: string; autoJoinPolicy: string }): void
      requestSession(): Promise<void>
      getCurrentSession(): {
        loadMedia(request: unknown): Promise<void>
      } | null
    }
  }
}

interface ChromeCastMedia {
  MediaInfo: new (contentId: string, contentType: string) => { streamType: string }
  LoadRequest: new (mediaInfo: unknown) => unknown
  StreamType: { LIVE: string }
}

interface ChromeCastGlobal {
  media: ChromeCastMedia
  AutoJoinPolicy: { ORIGIN_SCOPED: string }
}

declare global {
  interface Window {
    __onGCastApiAvailable?: (isAvailable: boolean) => void
    cast?: { framework?: CastFramework }
    chrome?: { cast?: ChromeCastGlobal }
  }
}

export function isLoopbackUrl(rawUrl: string): boolean {
  try {
    const parsed = new URL(rawUrl)
    return parsed.hostname === '127.0.0.1' || parsed.hostname === 'localhost' || parsed.hostname === '::1'
  } catch {
    return false
  }
}

export function isCastSdkReady(): boolean {
  return Boolean(window.cast?.framework?.CastContext && window.chrome?.cast?.media)
}

export function registerCastAvailabilityListener(onChange: (available: boolean) => void): () => void {
  if (isCastSdkReady()) {
    configureCastContext()
    onChange(true)
    return () => {}
  }

  const prev = window.__onGCastApiAvailable
  window.__onGCastApiAvailable = (available: boolean) => {
    prev?.(available)
    if (available && isCastSdkReady()) {
      configureCastContext()
      onChange(true)
    } else {
      onChange(false)
    }
  }

  return () => {
    if (window.__onGCastApiAvailable) {
      window.__onGCastApiAvailable = prev
    }
  }
}

function configureCastContext(): void {
  const ctx = window.cast?.framework?.CastContext.getInstance()
  const autoJoin = window.chrome?.cast?.AutoJoinPolicy.ORIGIN_SCOPED ?? 'origin_scoped'
  ctx?.setOptions({
    receiverApplicationId: DEFAULT_MEDIA_RECEIVER_APP_ID,
    autoJoinPolicy: autoJoin,
  })
}

export async function castHlsStream(streamUrl: string): Promise<void> {
  if (!isCastSdkReady()) {
    throw new Error('Google Cast SDK is not ready. Open in Chrome on a network with a Cast device (or use Chrome menu -> Cast tab).')
  }
  if (isLoopbackUrl(streamUrl)) {
    throw new Error('Your TV cannot reach 127.0.0.1/localhost. Use your laptop LAN IP in the HLS URL, or use Chrome menu -> Cast tab.')
  }

  configureCastContext()
  const ctx = window.cast!.framework!.CastContext.getInstance()
  let session = ctx.getCurrentSession()
  if (!session) {
    await ctx.requestSession()
    session = ctx.getCurrentSession()
  }
  if (!session) {
    throw new Error('No Cast session was started.')
  }

  const mediaNs = window.chrome!.cast!.media
  const mediaInfo = new mediaNs.MediaInfo(streamUrl, 'application/vnd.apple.mpegurl')
  mediaInfo.streamType = mediaNs.StreamType.LIVE
  const request = new mediaNs.LoadRequest(mediaInfo)
  await session.loadMedia(request)
}
