"""Generate E2E OFAT variation media fixtures under benchmark/media/fixtures/variations/."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

MEDIA_ROOT = Path(__file__).resolve().parent.parent
MEDIA_01 = MEDIA_ROOT / "fixtures" / "canonical" / "Media-01" / "source.mkv"
MEDIA_02 = MEDIA_ROOT / "fixtures" / "canonical" / "Media-02" / "source.mkv"
OUT_ROOT = MEDIA_ROOT / "fixtures" / "variations"


def run_ffmpeg(src: Path, out: Path, args: list[str]) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists() and out.stat().st_size > 0:
        print(f"[SKIP] {out.relative_to(MEDIA_ROOT)}")
        return
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(src), *args, str(out)]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg failed for {out.name}: {proc.stderr.strip()}")
    print(f"[OK]   {out.relative_to(MEDIA_ROOT)} ({out.stat().st_size // 1024} KB)")


def main() -> int:
    # VAR-01: FPS (24, 30, 50, 60)
    for fps in (24, 50, 60):
        run_ffmpeg(MEDIA_01, OUT_ROOT / "var01_fps" / f"720p_{fps}fps.mkv", [
            "-t", "30", "-r", str(fps), "-c:v", "libx264", "-preset", "veryfast",
            "-b:v", "2500k", "-maxrate", "2500k", "-bufsize", "5000k", "-g", str(fps * 2), "-bf", "0", "-c:a", "copy",
        ])
    run_ffmpeg(MEDIA_01, OUT_ROOT / "var01_fps" / "720p_30fps.mkv", ["-t", "30", "-c", "copy"])

    # VAR-02: Resolution (360p, 480p, 720p, 1080p)
    for label, scale, br in [("360p", "640:360", "800k"), ("480p", "854:480", "1200k"), ("1080p", "1920:1080", "4500k")]:
        run_ffmpeg(MEDIA_01, OUT_ROOT / "var02_resolution" / f"{label}_30fps.mkv", [
            "-t", "30", "-vf", f"scale={scale}", "-c:v", "libx264", "-preset", "veryfast",
            "-b:v", br, "-g", "60", "-bf", "0", "-c:a", "copy",
        ])
    run_ffmpeg(MEDIA_01, OUT_ROOT / "var02_resolution" / "720p_30fps.mkv", ["-t", "30", "-c", "copy"])

    # VAR-03: Codec (H264+AAC, H264+Opus, VP8+Opus, VP9+Opus, AV1+Opus)
    run_ffmpeg(MEDIA_01, OUT_ROOT / "var03_codec" / "720p30_h264_aac.mkv", ["-t", "30", "-c", "copy"])
    run_ffmpeg(MEDIA_02, OUT_ROOT / "var03_codec" / "720p30_h264_opus.mkv", ["-t", "30", "-c", "copy"])
    run_ffmpeg(MEDIA_02, OUT_ROOT / "var03_codec" / "720p30_vp8_opus.webm", [
        "-t", "30", "-c:v", "libvpx", "-b:v", "2500k", "-deadline", "realtime", "-cpu-used", "8", "-c:a", "copy",
    ])
    run_ffmpeg(MEDIA_02, OUT_ROOT / "var03_codec" / "720p30_vp9_opus.webm", [
        "-t", "30", "-c:v", "libvpx-vp9", "-b:v", "2500k", "-deadline", "realtime", "-cpu-used", "8", "-c:a", "copy",
    ])
    run_ffmpeg(MEDIA_02, OUT_ROOT / "var03_codec" / "720p30_av1_opus.mkv", [
        "-t", "30", "-c:v", "libsvtav1", "-preset", "10", "-b:v", "2500k", "-g", "60", "-c:a", "copy",
    ])

    # VAR-04: Video Bitrate (500k, 1000k, 2500k, 4000k, 6000k)
    for kbps in (500, 1000, 2500, 4000, 6000):
        run_ffmpeg(MEDIA_01, OUT_ROOT / "var04_bitrate" / f"720p30_{kbps}k.mkv", [
            "-t", "30", "-c:v", "libx264", "-preset", "veryfast",
            "-b:v", f"{kbps}k", "-maxrate", f"{kbps}k", "-bufsize", f"{kbps * 2}k", "-g", "60", "-bf", "0", "-c:a", "copy",
        ])

    # VAR-05: GOP / Keyframe Interval (30f, 60f, 120f)
    for gop in (30, 60, 120):
        run_ffmpeg(MEDIA_01, OUT_ROOT / "var05_gop" / f"720p30_gop{gop}.mkv", [
            "-t", "30", "-c:v", "libx264", "-preset", "veryfast",
            "-b:v", "2500k", "-g", str(gop), "-keyint_min", str(gop), "-sc_threshold", "0", "-bf", "0", "-c:a", "copy",
        ])

    # VAR-06: Audio Bitrate (64k, 128k, 192k, 256k)
    for ak in (64, 128, 192, 256):
        run_ffmpeg(MEDIA_01, OUT_ROOT / "var06_audio_bitrate" / f"720p30_a{ak}k.mkv", [
            "-t", "30", "-c:v", "copy", "-c:a", "aac", "-b:a", f"{ak}k",
        ])

    # VAR-09: Soak Duration (30s, 5m; 30m generated when needed or use Media-01)
    run_ffmpeg(MEDIA_01, OUT_ROOT / "var09_soak" / "soak_30s.mkv", ["-t", "30", "-c", "copy"])
    run_ffmpeg(MEDIA_01, OUT_ROOT / "var09_soak" / "soak_5m.mkv", ["-t", "300", "-c", "copy"])

    # VAR-11: Rate Control & B-frames (CBR bf=0, VBR bf=0, VBR bf=2)
    run_ffmpeg(MEDIA_01, OUT_ROOT / "var11_rate_control" / "720p30_cbr_bf0.mkv", [
        "-t", "30", "-c:v", "libx264", "-preset", "veryfast",
        "-b:v", "2500k", "-minrate", "2500k", "-maxrate", "2500k", "-bufsize", "5000k", "-x264-params", "nal-hrd=cbr", "-g", "60", "-bf", "0", "-c:a", "copy",
    ])
    run_ffmpeg(MEDIA_01, OUT_ROOT / "var11_rate_control" / "720p30_vbr_bf0.mkv", [
        "-t", "30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-maxrate", "4000k", "-bufsize", "8000k", "-g", "60", "-bf", "0", "-c:a", "copy",
    ])
    run_ffmpeg(MEDIA_01, OUT_ROOT / "var11_rate_control" / "720p30_vbr_bf2.mkv", [
        "-t", "30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-maxrate", "4000k", "-bufsize", "8000k", "-g", "60", "-bf", "2", "-c:a", "copy",
    ])

    # VAR-13: Audio Sample Rate & Channels (44.1k stereo, 48k mono, 44.1k mono)
    run_ffmpeg(MEDIA_01, OUT_ROOT / "var13_audio_format" / "720p30_44k1_stereo.mkv", [
        "-t", "30", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2",
    ])
    run_ffmpeg(MEDIA_01, OUT_ROOT / "var13_audio_format" / "720p30_48k_mono.mkv", [
        "-t", "30", "-c:v", "copy", "-c:a", "aac", "-b:a", "96k", "-ar", "48000", "-ac", "1",
    ])
    run_ffmpeg(MEDIA_01, OUT_ROOT / "var13_audio_format" / "720p30_44k1_mono.mkv", [
        "-t", "30", "-c:v", "copy", "-c:a", "aac", "-b:a", "96k", "-ar", "44100", "-ac", "1",
    ])

    return 0


if __name__ == "__main__":
    sys.exit(main())
