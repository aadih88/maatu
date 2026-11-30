"""Tests audio_cut.cut_segment against a synthetic tone generated at test
time into tmp_path -- never a committed audio file (CLAUDE.md rule 13)."""

import wave
import struct
import math

from app import audio_cut

RATE = 16000


def _write_tone(path, duration_s=2.0, freq=440):
    n_samples = int(RATE * duration_s)
    with wave.open(str(path), "w") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        frames = b"".join(
            struct.pack("<h", int(3000 * math.sin(2 * math.pi * freq * i / RATE)))
            for i in range(n_samples)
        )
        f.writeframes(frames)


def test_cut_segment_produces_expected_duration(tmp_path):
    src = tmp_path / "tone.wav"
    out = tmp_path / "cut.wav"
    _write_tone(src, duration_s=2.0)

    audio_cut.cut_segment(str(src), str(out), 500, 1500)

    assert out.exists()
    with wave.open(str(out), "r") as f:
        duration_ms = 1000 * f.getnframes() / f.getframerate()
    assert 900 <= duration_ms <= 1100  # ~1000ms requested, allow decode rounding
