# Canonical Media Generation

Canonical fixtures (`Media-01` and `Media-02`) are 30-minute synthetic H.264/AVC (720p30 CFR, 60-frame GOP, 0 B-frames) Matroska files with synchronized 10-second visual/audio markers (`testsrc2` + 440 Hz/1200 Hz tones).

Their exact FFmpeg generation commands, target specifications, and SHA-256 checksums are preserved in:
- `../fixtures/canonical/Media-01/metadata.json`
- `../fixtures/canonical/Media-02/metadata.json`

Do not regenerate or overwrite canonical fixtures unless their SHA-256 checksum fails validation.
