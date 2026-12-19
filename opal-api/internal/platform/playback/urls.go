package playback

import (
	"fmt"

	"opal-api/internal/platform/config"
)

// StreamInput contains the minimal fields needed to resolve ingest/playback URLs.
// Decoupled from feature modules so future modules can reuse URLProvider cleanly.
type StreamInput struct {
	StreamKey      string
	IngestProtocol string
	PlaybackMode   string
}

// StreamURLs contains resolved ingest and playback endpoints for a stream.
type StreamURLs struct {
	IngestURL  string `json:"ingestUrl"`
	HLSURL     string `json:"hlsUrl,omitempty"`
	WHEPURL    string `json:"whepUrl,omitempty"`
	MediaPath  string `json:"mediaPath"`
	OriginNode string `json:"originNode"` // "srs" (Path A) or "mediamtx" (Paths B/C/D)
}

// URLProvider resolves ingest and playback URLs for a stream.
// Swap OriginURLProvider for a CloudflareR2URLProvider in production to emit signed CDN URLs.
type URLProvider interface {
	Resolve(in StreamInput) StreamURLs
}

// OriginURLProvider builds direct SRS / MediaMTX URLs matching the repo's Path A/B/C/D topology:
//   - Path A (RTMP/RTMPS/SRT) -> SRS (live/<key>, HLS :8080)
//   - Path B (RTSP/RTSPS)     -> MediaMTX (live/<key>, HLS :8888)
//   - Path C/Dual (WHIP+HLS)  -> MediaMTX (hls/<key>, HLS whip_hls/<key>, WHEP hls/<key>/whep)
//   - Path D (WHIP+WHEP)      -> MediaMTX (rtc/<key>, WHEP rtc/<key>/whep)
type OriginURLProvider struct {
	cfg config.Config
}

// NewOriginURLProvider constructs an OriginURLProvider using runtime config.
func NewOriginURLProvider(cfg config.Config) *OriginURLProvider {
	return &OriginURLProvider{cfg: cfg}
}

func (p *OriginURLProvider) Resolve(in StreamInput) StreamURLs {
	key := in.StreamKey

	switch in.IngestProtocol {
	case "rtmp":
		return StreamURLs{
			IngestURL:  fmt.Sprintf("%s/%s", p.cfg.SRSRTMPIngestBase, key),
			HLSURL:     fmt.Sprintf("%s/%s.m3u8", p.cfg.SRSHLSPlaybackBase, key),
			MediaPath:  "live/" + key,
			OriginNode: "srs",
		}
	case "rtmps":
		return StreamURLs{
			IngestURL:  fmt.Sprintf("%s/%s", p.cfg.SRSRTMPSIngestBase, key),
			HLSURL:     fmt.Sprintf("%s/%s.m3u8", p.cfg.SRSHLSPlaybackBase, key),
			MediaPath:  "live/" + key,
			OriginNode: "srs",
		}
	case "srt":
		return StreamURLs{
			IngestURL:  fmt.Sprintf("%s?streamid=#!::r=live/%s,m=publish", p.cfg.SRSSRTIngestBase, key),
			HLSURL:     fmt.Sprintf("%s/%s.m3u8", p.cfg.SRSHLSPlaybackBase, key),
			MediaPath:  "live/" + key,
			OriginNode: "srs",
		}
	case "rtsp":
		return StreamURLs{
			IngestURL:  fmt.Sprintf("%s/live/%s", p.cfg.MTXRTSPIngestBase, key),
			HLSURL:     fmt.Sprintf("%s/live/%s/index.m3u8", p.cfg.MTXHLSPlaybackBase, key),
			MediaPath:  "live/" + key,
			OriginNode: "mediamtx",
		}
	case "rtsps":
		return StreamURLs{
			IngestURL:  fmt.Sprintf("%s/live/%s", p.cfg.MTXRTSPSIngestBase, key),
			HLSURL:     fmt.Sprintf("%s/live/%s/index.m3u8", p.cfg.MTXHLSPlaybackBase, key),
			MediaPath:  "live/" + key,
			OriginNode: "mediamtx",
		}
	case "whip":
		if in.PlaybackMode == "whep" {
			// Path D: WHIP -> WHEP only (no FFmpeg, no HLS).
			return StreamURLs{
				IngestURL:  fmt.Sprintf("%s/rtc/%s/whip", p.cfg.MTXWHIPIngestBase, key),
				WHEPURL:    fmt.Sprintf("%s/rtc/%s/whep", p.cfg.MTXWHEPPlaybackBase, key),
				MediaPath:  "rtc/" + key,
				OriginNode: "mediamtx",
			}
		}
		// Path C / Dual: WHIP -> MediaMTX HLS (via Opus->AAC bridge) + direct WHEP.
		urls := StreamURLs{
			IngestURL:  fmt.Sprintf("%s/hls/%s/whip", p.cfg.MTXWHIPIngestBase, key),
			HLSURL:     fmt.Sprintf("%s/whip_hls/%s/index.m3u8", p.cfg.MTXHLSPlaybackBase, key),
			MediaPath:  "hls/" + key,
			OriginNode: "mediamtx",
		}
		if in.PlaybackMode == "dual" {
			urls.WHEPURL = fmt.Sprintf("%s/hls/%s/whep", p.cfg.MTXWHEPPlaybackBase, key)
		}
		return urls
	default:
		return StreamURLs{
			MediaPath:  "live/" + key,
			OriginNode: "srs",
		}
	}
}
