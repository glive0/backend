package events

import (
	"time"

	"opal-api/internal/platform/playback"
)

// Status represents the lifecycle state of a live event.
type Status string

const (
	StatusScheduled    Status = "scheduled"
	StatusLive         Status = "live"
	StatusReconnecting Status = "reconnecting"
	StatusEnded        Status = "ended"
)

// IngestProtocol identifies the publisher transport protocol.
type IngestProtocol string

const (
	ProtocolRTMP  IngestProtocol = "rtmp"
	ProtocolRTMPS IngestProtocol = "rtmps"
	ProtocolSRT   IngestProtocol = "srt"
	ProtocolRTSP  IngestProtocol = "rtsp"
	ProtocolRTSPS IngestProtocol = "rtsps"
	ProtocolWHIP  IngestProtocol = "whip"
)

// IsValid reports whether p is a supported ingest protocol.
func (p IngestProtocol) IsValid() bool {
	switch p {
	case ProtocolRTMP, ProtocolRTMPS, ProtocolSRT, ProtocolRTSP, ProtocolRTSPS, ProtocolWHIP:
		return true
	default:
		return false
	}
}

// PlaybackMode identifies how viewers consume the stream.
type PlaybackMode string

const (
	PlaybackHLS  PlaybackMode = "hls"
	PlaybackWHEP PlaybackMode = "whep"
	PlaybackDual PlaybackMode = "dual"
)

// IsValid reports whether m is a supported playback mode.
func (m PlaybackMode) IsValid() bool {
	switch m {
	case PlaybackHLS, PlaybackWHEP, PlaybackDual:
		return true
	default:
		return false
	}
}

// Event is the core tenant-scoped control-plane entity tying a broadcast to stream credentials and URLs.
type Event struct {
	ID             string         `json:"id"`
	TenantID       string         `json:"tenantId"`
	Title          string         `json:"title"`
	Status         Status         `json:"status"`
	StreamKey      string         `json:"streamKey"`
	IngestProtocol IngestProtocol `json:"ingestProtocol"`
	PlaybackMode   PlaybackMode   `json:"playbackMode"`

	// Fencing / continuity fields updated by infra hooks and hls-agent.
	Epoch        int64  `json:"epoch"`
	ConnectionID string `json:"connectionId,omitempty"`
	HLSSeq       int64  `json:"hlsSeq"`
	LastSegment  string `json:"lastSegment,omitempty"`

	CreatedAt time.Time  `json:"createdAt"`
	UpdatedAt time.Time  `json:"updatedAt"`
	StartedAt *time.Time `json:"startedAt,omitempty"`
	EndedAt   *time.Time `json:"endedAt,omitempty"`
}

// Response is the API representation returned to clients.
type Response struct {
	Event Event               `json:"event"`
	URLs  playback.StreamURLs `json:"urls"`
}

// StreamStateUpdate captures progress reported by hls-agent sidecars.
type StreamStateUpdate struct {
	HLSSeq        int64  `json:"hlsSeq"`
	LastSegment   string `json:"lastSegment,omitempty"`
	Discontinuity bool   `json:"discontinuity,omitempty"`
}
