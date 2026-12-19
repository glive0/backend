"""Unit tests for the 20-parameter FFmpeg Publisher Simulator."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

PUBLISHER_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PUBLISHER_ROOT))

from config_loader import load_and_validate_config, parse_set_overrides  # noqa: E402
from ffmpeg_builder import build_ffmpeg_command  # noqa: E402
from media_resolver import resolve_media_source  # noqa: E402
from publish import build_publish_command  # noqa: E402


class TestPublisherSimulator(unittest.TestCase):
    def test_default_config_loads_20_parameters(self) -> None:
        resolved = load_and_validate_config()
        pub = resolved.raw["publisher"]
        self.assertEqual(resolved.width, 1280)
        self.assertEqual(resolved.height, 720)
        self.assertEqual(pub["video"]["fps"], 30)
        self.assertEqual(pub["video"]["bitrate"], "2500k")
        self.assertEqual(pub["video"]["codec"], "h264")
        self.assertEqual(pub["video"]["profile"], "main")
        self.assertEqual(pub["video"]["b_frames"], 0)
        self.assertEqual(pub["video"]["pixel_format"], "yuv420p")
        self.assertEqual(pub["audio"]["codec"], "aac")
        self.assertEqual(pub["audio"]["profile"], "aac_low")
        self.assertEqual(pub["audio"]["sample_rate"], 48000)
        self.assertEqual(pub["audio"]["channels"], 2)
        self.assertIs(pub["abr"]["enabled"], False)
        self.assertEqual(pub["transport"]["protocol"], "rtmp")
        self.assertEqual(pub["transport"]["srt"]["latency_ms"], 120)
        self.assertEqual(resolved.path_slug, "rtmp_hls")

        cmd = build_ffmpeg_command(resolved, Path("dummy.mkv"))
        self.assertIn("-bf", cmd)
        self.assertIn("-profile:a", cmd)
        self.assertIn("aac_low", cmd)

    def test_portrait_orientation_swaps_landscape_dimensions(self) -> None:
        overrides = parse_set_overrides([
            "video.resolution=1280x720",
            "video.orientation=portrait",
        ])
        resolved = load_and_validate_config(overrides=overrides)
        self.assertEqual((resolved.width, resolved.height), (720, 1280))
        cmd = build_ffmpeg_command(resolved, Path("dummy.mkv"))
        self.assertIn(
            "scale=720:1280:force_original_aspect_ratio=decrease,pad=720:1280:(ow-iw)/2:(oh-ih)/2,setsar=1",
            cmd,
        )

    def test_whip_auto_selects_opus_and_rejects_explicit_aac(self) -> None:
        ok = load_and_validate_config(overrides=parse_set_overrides(["transport.protocol=whip"]))
        self.assertEqual(ok.raw["publisher"]["audio"]["codec"], "opus")
        cmd = build_ffmpeg_command(ok, Path("dummy.mkv"))
        self.assertIn("libopus", cmd)
        self.assertIn("whip", cmd)
        self.assertNotIn("-profile:a", cmd)

        with self.assertRaisesRegex(ValueError, "WHIP requires audio.codec='opus'"):
            load_and_validate_config(overrides=parse_set_overrides([
                "transport.protocol=whip",
                "audio.codec=aac",
            ]))

    def test_rtmp_rejects_opus_audio(self) -> None:
        with self.assertRaisesRegex(ValueError, "requires audio.codec='aac'"):
            load_and_validate_config(overrides=parse_set_overrides([
                "transport.protocol=rtmp",
                "audio.codec=opus",
            ]))

    def test_srt_latency_and_cbr_and_vbr_flags(self) -> None:
        srt_cfg = load_and_validate_config(overrides=parse_set_overrides([
            "transport.protocol=srt",
            "srt.latency_ms=150",
            "video.rate_control=cbr",
            "video.bitrate=3000k",
        ]))
        cmd = build_ffmpeg_command(srt_cfg, Path("dummy.mkv"))
        self.assertIn("-minrate", cmd)
        self.assertIn("3000k", cmd)
        self.assertTrue(any("latency=150000" in part for part in cmd))

        vbr_cfg = load_and_validate_config(overrides=parse_set_overrides([
            "video.rate_control=vbr",
            "video.bitrate=2000k",
        ]))
        vbr_cmd = build_ffmpeg_command(vbr_cfg, Path("dummy.mkv"))
        self.assertNotIn("-minrate", vbr_cmd)
        self.assertIn("3000k", vbr_cmd)

    def test_disable_audio_or_video_flags(self) -> None:
        no_aud = load_and_validate_config(overrides=parse_set_overrides(["audio.enabled=false"]))
        self.assertIn("-an", build_ffmpeg_command(no_aud, Path("dummy.mkv")))

        no_vid = load_and_validate_config(overrides=parse_set_overrides(["video.enabled=false"]))
        self.assertIn("-vn", build_ffmpeg_command(no_vid, Path("dummy.mkv")))

    def test_legacy_build_publish_command_compatibility(self) -> None:
        cmd = build_publish_command("whip_hls", "test_key", Path("dummy.mkv"), duration_s=15, gop_frames=30, strict_gop=True)
        self.assertIn("libx264", cmd)
        self.assertIn("libopus", cmd)
        self.assertIn("-sc_threshold", cmd)

    def test_media_resolver_downloads_missing_resolution_from_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            manifest = tmp_path / "manifest.json"
            expected_file = tmp_path / "1080p.mp4"
            manifest.write_text(json.dumps({
                "assets": [
                    {
                        "id": "ext-1080p30",
                        "localPath": str(expected_file),
                        "downloadUrl": "https://example.com/1080p.mp4",
                        "resolution": "1920x1080",
                        "frameRate": "30/1 CFR",
                    }
                ]
            }), encoding="utf-8")

            resolved = load_and_validate_config(overrides=parse_set_overrides(["video.resolution=1920x1080"]))
            with mock.patch("media_resolver.download_media_from_url", return_value=expected_file) as dl_mock:
                out = resolve_media_source(resolved.raw, 1920, 1080, manifest_path=manifest)
                self.assertEqual(out, expected_file)
                dl_mock.assert_called_once()

    def test_recommended_profiles_inherit_default_baseline(self) -> None:
        expected = {
            "default_720p30": ("1280x720", 30, "2500k", 2),
            "low_360p30": ("640x360", 30, "600k", 2),
            "medium_480p30": ("854x480", 30, "1000k", 2),
            "high_1080p30": ("1920x1080", 30, "4500k", 2),
            "hfr_720p60": ("1280x720", 60, "4000k", 2),
            "low_latency_720p30": ("1280x720", 30, "2500k", 1),
            "ultra_hd_4k30": ("3840x2160", 30, "15000k", 2),
        }
        profiles_dir = PUBLISHER_ROOT / "configs" / "profiles"
        for name, (res, fps, bitrate, gop_s) in expected.items():
            resolved = load_and_validate_config(scenario_path=profiles_dir / f"{name}.yaml")
            vid = resolved.raw["publisher"]["video"]
            aud = resolved.raw["publisher"]["audio"]
            self.assertEqual(vid["resolution"], res, name)
            self.assertEqual(vid["fps"], fps, name)
            self.assertEqual(vid["bitrate"], bitrate, name)
            self.assertEqual(vid["gop_seconds"], gop_s, name)
            self.assertEqual(vid["codec"], "h264", name)
            self.assertEqual(vid["profile"], "main", name)
            self.assertEqual(vid["b_frames"], 0, name)
            self.assertEqual(vid["pixel_format"], "yuv420p", name)
            self.assertEqual(aud["codec"], "aac", name)
            self.assertEqual(aud["profile"], "aac_low", name)
            self.assertIs(resolved.raw["publisher"]["abr"]["enabled"], False, name)

    def test_hfr_60fps_prefers_genuine_60fps_fixture_and_benchmark_cmd(self) -> None:
        sys.path.insert(0, str(PUBLISHER_ROOT.parent))
        from run_benchmark import _classify_fixture_fidelity, build_marker_publish_command, format_markdown_row  # noqa: E402

        self.assertEqual(_classify_fixture_fidelity("1920x1080", 3840, 2160, 30.0, 30), "upscaled_encoder_benchmark")
        self.assertEqual(_classify_fixture_fidelity("3840x2160", 3840, 2160, 30.0, 30), "native_or_downscaled")
        self.assertEqual(_classify_fixture_fidelity("1280x720", 1280, 720, 30.0, 60), "duplicated_fps_encoder_benchmark")

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            manifest = tmp_path / "manifest.json"
            file_720p30 = tmp_path / "720p30.mkv"
            file_720p30.write_bytes(b"30fps")
            file_1080p60 = tmp_path / "1080p60.mp4"
            manifest.write_text(json.dumps({
                "assets": [
                    {
                        "id": "Media-01",
                        "localPath": str(file_720p30),
                        "downloadUrl": "not_applicable",
                        "resolution": "1280x720",
                        "frameRate": "30/1 CFR",
                    },
                    {
                        "id": "ext-1080p60",
                        "localPath": str(file_1080p60),
                        "downloadUrl": "https://example.com/60fps.mp4",
                        "resolution": "1920x1080",
                        "frameRate": "60/1 CFR",
                    },
                ]
            }), encoding="utf-8")

            resolved = load_and_validate_config(
                scenario_path=PUBLISHER_ROOT / "configs" / "profiles" / "hfr_720p60.yaml"
            )
            with mock.patch("media_resolver.download_media_from_url", return_value=file_1080p60) as dl_mock:
                out = resolve_media_source(resolved.raw, resolved.width, resolved.height, manifest_path=manifest)
                self.assertEqual(out, file_1080p60)
                dl_mock.assert_called_once()

        # Verify benchmark marker command honors 4K30 resolution & bitrate (no hardcoded 720p30)
        uhd = load_and_validate_config(
            scenario_path=PUBLISHER_ROOT / "configs" / "profiles" / "ultra_hd_4k30.yaml"
        )
        cmd = build_marker_publish_command(uhd, Path("dummy.mkv"), duration_sec=30)
        self.assertTrue(any("scale=3840:2160" in c for c in cmd))
        self.assertIn("15000k", cmd)

        row = format_markdown_row("rtmp", {
            "1_startup_time_ms": 3000.0,
            "2_playback_success_rate_pct": 100.0,
            "3_glass_to_glass_latency_ms": 5000.0,
            "3a_server_upstream_delay_ms": 1000.0,
            "3b_player_delay_ms": 4000.0,
            "4_rebuffering_ratio_pct": 0.0,
            "5_rebuffering_count": 0,
            "6_playback_continuity_pct": 100.0,
            "7_dropped_frame_ratio_pct": 0.5,
            "8_video_freeze_duration_ms": 0.0,
            "9_av_sync_ms": 10.0,
            "10_recovery_time_ms": None,
            "targets_met_label": "9/9",
            "score": 10.0,
            "grade": "Excellent",
        })
        self.assertIn("| **RTMP** | SRS | 3000.0 ms | 100.0% | 5.0 (1.0 + 4.0) |", row)
        self.assertIn("9/9 | **10.0** | **Excellent** |", row)


if __name__ == "__main__":
    unittest.main()
