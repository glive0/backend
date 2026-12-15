"""Generates separate derived FFmpeg marker fixtures and live marker overlays without modifying canonical Media-01/Media-02 (MED-25)."""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path


def build_marker_fixture_command(source_path: Path, output_path: Path, duration_sec: int = 30) -> list[str]:
    """Build FFmpeg command to burn wall-clock/frame timecode into a separate derived fixture."""
    vf = "drawtext=text='%{pts\\:hms}':x=20:y=20:fontsize=36:fontcolor=white:box=1:boxcolor=black@0.7"
    return [
        "ffmpeg", "-y", "-i", str(source_path),
        "-t", str(duration_sec),
        "-vf", vf,
        "-c:v", "libx264", "-preset", "veryfast", "-g", "60",
        "-c:a", "copy",
        str(output_path),
    ]


def generate_sync_marker_fixture(source_path: Path, output_path: Path, duration_sec: int = 30) -> Path:
    """Generate a separate derived 1Hz beep+video fixture for UX-11 without modifying canonical media."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-i", str(source_path),
        "-f", "lavfi", "-i", "aevalsrc=sin(2*PI*1000*t)*lt(mod(t\\,1)\\,0.25):s=48000:channel_layout=stereo",
        "-t", str(duration_sec),
        "-map", "0:v", "-map", "1:a",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
        str(output_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"Failed to generate sync marker fixture: {proc.stderr.strip()}")
    return output_path


def _render_marker_strip(epoch_ms: int, flash: bool) -> bytes:
    """Render 400x32 RGB24 strip: 4 magic bits (1,0,1,0) + 44-bit epoch_ms + 1 flash bit + 1 pad."""
    bits = [1, 0, 1, 0]
    for shift in range(43, -1, -1):
        bits.append((epoch_ms >> shift) & 1)
    bits.append(1 if flash else 0)
    bits.append(0)
    row = b"".join((b"\xff\xff\xff" * 8) if b else (b"\x00\x00\x00" * 8) for b in bits)
    return row * 32


def publish_marker_rtmp(
    source_path: Path,
    rtmp_url: str,
    duration_sec: int = 20,
    fmt: str = "flv",
    audio_codec: str = "aac",
    gop_frames: int = 30,
    strict_gop: bool = False,
) -> int:
    """Publish Media-01 video + live binary wall-clock marker + 1Hz flash/tone sync for UX-03/UX-11."""
    tls_args = ["-tls_verify", "0"] if rtmp_url.startswith(("rtmps://", "rtsps://")) else []
    sc_args = ["-sc_threshold", "0"] if strict_gop else []
    cmd = [
        "ffmpeg", "-y", "-re", "-stream_loop", "-1", "-i", str(source_path),
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "400x32", "-r", "30", "-i", "pipe:0",
        "-filter_complex", "[0:v][1:v]overlay=0:0[v]",
        "-map", "[v]", "-map", "0:a",
        "-t", str(duration_sec),
        "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency", "-g", str(gop_frames),
        *sc_args,
        "-c:a", audio_codec, "-b:a", "128k",
        *tls_args,
        "-f", fmt, rtmp_url,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    assert proc.stdin is not None
    start = time.monotonic()
    frame_idx = 0
    try:
        while time.monotonic() - start < duration_sec + 2 and proc.poll() is None:
            epoch_ms = int(time.time() * 1000)
            frame = _render_marker_strip(epoch_ms, flash=(frame_idx % 30 < 8))
            proc.stdin.write(frame)
            proc.stdin.flush()
            frame_idx += 1
            next_t = start + (frame_idx / 30.0)
            sleep_s = next_t - time.monotonic()
            if sleep_s > 0:
                time.sleep(sleep_s)
    except BrokenPipeError:
        pass
    finally:
        try:
            proc.stdin.close()
        except Exception:
            pass
        proc.wait(timeout=5)
    return proc.returncode or 0


if __name__ == "__main__":
    if len(sys.argv) >= 3:
        sys.exit(
            publish_marker_rtmp(
                Path(sys.argv[1]),
                sys.argv[2],
                int(sys.argv[3]) if len(sys.argv) > 3 else 20,
                sys.argv[4] if len(sys.argv) > 4 else "flv",
                sys.argv[5] if len(sys.argv) > 5 else "aac",
                int(sys.argv[6]) if len(sys.argv) > 6 else 30,
                sys.argv[7].lower() in {"1", "true", "yes"} if len(sys.argv) > 7 else False,
            )
        )
