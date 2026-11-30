"""Offline, non-ASR word-boundary detector for short, deliberately-paced
phrase recordings (Aditya's 4-5 word clips). This is signal processing, not
speech recognition: it finds gaps (silence) in the waveform and reports the
voiced segments between them. It does not know or guess what any word is --
the Kannada text for each lesson is supplied separately, by the person who
recorded it (see content/lessons.json).

This is the documented fallback this project uses whenever automated timing
can't be trusted outright (CLAUDE.md rule 11 / SPEC S1): segment boundaries
here are approximate and must be sanity-checked (segment count vs. known
word count, plausible per-segment duration) before use, same spirit as
app/timing_quality.py's objective checks on ASR timings.

Usage: python tools/word_split.py <audio_file> [expected_word_count]
Prints detected voiced segments (start_ms, end_ms, duration_ms) as JSON.
"""

import json
import sys

import av
import numpy as np

FRAME_MS = 20
MIN_SILENCE_MS = 120
MIN_SEGMENT_MS = 80


def _to_mono(arr: np.ndarray, channels: int) -> np.ndarray:
    """frame.to_ndarray() shape depends on the decoded sample format: planar
    formats (e.g. fltp, from most m4a/mp3 sources) give (channels, samples)
    -- averaging axis 0 is correct. Packed/interleaved formats (e.g. s16,
    which our own pcm_s16le-encoded trimmed .wav files use) give
    (1, samples*channels) with channels interleaved in that single row --
    averaging axis 0 there is a no-op and silently halves the effective
    sample rate (every real stereo sample pair gets counted as two mono
    samples), doubling every downstream timestamp. Reshape first in that
    case. Found by auto_segment.py reporting a ~2x-too-long duration for a
    104s clip -- see docs/decisions.md, 2026-11-30."""
    if arr.ndim != 2:
        return arr
    if arr.shape[0] == channels and channels > 1:
        return arr.mean(axis=0)
    if arr.shape[0] == 1 and channels > 1:
        return arr.reshape(-1).reshape(-1, channels).mean(axis=1)
    return arr.mean(axis=0)


def _decode_mono_pcm(path: str):
    container = av.open(path)
    stream = container.streams.audio[0]
    rate = stream.rate
    channels = stream.channels
    chunks = []
    try:
        for frame in container.decode(stream):
            arr = _to_mono(frame.to_ndarray(), channels)
            chunks.append(arr.astype(np.float32))
    except av.error.InvalidDataError:
        # Some real-world mp3 recordings have a few bad/truncated bytes at
        # the very end (trailing tag, abrupt stop) -- use what decoded
        # cleanly rather than failing the whole file over a trailing glitch.
        pass
    container.close()
    samples = np.concatenate(chunks) if chunks else np.array([], dtype=np.float32)
    peak = np.abs(samples).max() if samples.size else 1.0
    if peak > 0:
        samples = samples / peak
    return samples, rate


def detect_segments(path: str) -> list[dict]:
    samples, rate = _decode_mono_pcm(path)
    frame_len = int(rate * FRAME_MS / 1000)
    if frame_len <= 0 or samples.size == 0:
        return []
    n_frames = len(samples) // frame_len
    energies = np.array([
        np.sqrt(np.mean(samples[i * frame_len:(i + 1) * frame_len] ** 2))
        for i in range(n_frames)
    ])
    threshold = max(energies.max() * 0.08, 1e-4)
    voiced = energies > threshold

    segments = []
    in_seg = False
    seg_start = 0
    silence_run = 0
    min_silence_frames = max(1, MIN_SILENCE_MS // FRAME_MS)

    for i, v in enumerate(voiced):
        if v:
            if not in_seg:
                in_seg = True
                seg_start = i
            silence_run = 0
        else:
            if in_seg:
                silence_run += 1
                if silence_run >= min_silence_frames:
                    seg_end = i - silence_run + 1
                    segments.append((seg_start, seg_end))
                    in_seg = False
                    silence_run = 0
    if in_seg:
        segments.append((seg_start, n_frames))

    result = []
    for start_f, end_f in segments:
        start_ms = start_f * FRAME_MS
        end_ms = end_f * FRAME_MS
        if end_ms - start_ms >= MIN_SEGMENT_MS:
            result.append({"start_ms": start_ms, "end_ms": end_ms, "duration_ms": end_ms - start_ms})
    return result


if __name__ == "__main__":
    path = sys.argv[1]
    expected = int(sys.argv[2]) if len(sys.argv) > 2 else None
    segs = detect_segments(path)
    print(json.dumps({"file": path, "expected_words": expected, "segments": segs, "count": len(segs)}, indent=2))
