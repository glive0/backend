export interface MediaDiagnostics {
  engine: string
  dimensions: string
  currentTime: number
  duration: number
  readyState: number
  networkStateLabel: string
  bufferedSeconds: number
}

const networkStateLabels = ['Empty', 'Idle', 'Loading', 'No source']

export function readMediaDiagnostics(
  media: HTMLVideoElement | null,
  engine = '—',
): MediaDiagnostics {
  if (!media) {
    return {
      engine,
      dimensions: 'N/A',
      currentTime: 0,
      duration: Number.NaN,
      readyState: 0,
      networkStateLabel: 'Empty',
      bufferedSeconds: 0,
    }
  }

  const bufferedEnd = media.buffered.length > 0
    ? media.buffered.end(media.buffered.length - 1)
    : media.currentTime

  return {
    engine,
    dimensions: media.videoWidth && media.videoHeight
      ? `${media.videoWidth} x ${media.videoHeight}`
      : 'N/A',
    currentTime: media.currentTime,
    duration: media.duration,
    readyState: media.readyState,
    networkStateLabel: networkStateLabels[media.networkState] ?? 'Unknown',
    bufferedSeconds: Math.max(0, bufferedEnd - media.currentTime),
  }
}

export function formatTime(seconds: number): string {
  if (seconds === Number.POSITIVE_INFINITY) return 'LIVE'
  if (!Number.isFinite(seconds) || seconds < 0) return 'N/A'

  const total = Math.floor(seconds)
  const hours = Math.floor(total / 3600)
  const minutes = Math.floor((total % 3600) / 60)
  const remainder = total % 60
  const secondsLabel = String(remainder).padStart(2, '0')
  if (hours > 0) {
    return `${hours}:${String(minutes).padStart(2, '0')}:${secondsLabel}`
  }
  return `${minutes}:${secondsLabel}`
}
