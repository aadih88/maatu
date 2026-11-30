"""Regression test for a real bug: frame.to_ndarray() returns (channels,
samples) for planar formats but (1, samples*channels) for packed/
interleaved formats (e.g. the pcm_s16le .wav files this project's own
audio_cut.cut_segment writes). Averaging axis 0 blindly is a no-op for the
packed case and silently doubles every downstream timestamp -- caught via
auto_segment.py reporting ~208s for a 104s clip. See docs/decisions.md,
2026-11-30."""

import struct
import wave

from tools.word_split import _decode_mono_pcm

RATE = 16000


def _write_stereo_tone(path, duration_s=2.0, freq=440):
    import math

    n_samples = int(RATE * duration_s)
    with wave.open(str(path), "w") as f:
        f.setnchannels(2)
        f.setsampwidth(2)
        f.setframerate(RATE)
        frames = []
        for i in range(n_samples):
            v = int(3000 * math.sin(2 * math.pi * freq * i / RATE))
            frames.append(struct.pack("<hh", v, v))  # interleaved L, R
        f.writeframes(b"".join(frames))


def test_decode_mono_pcm_reports_correct_duration_for_interleaved_stereo(tmp_path):
    path = tmp_path / "stereo_tone.wav"
    _write_stereo_tone(path, duration_s=2.0)

    samples, rate = _decode_mono_pcm(str(path))

    duration_s = len(samples) / rate
    assert 1.9 <= duration_s <= 2.1, (
        f"expected ~2.0s, got {duration_s:.3f}s -- stereo interleaved frames "
        "are being double-counted as mono samples"
    )
