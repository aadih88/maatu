"""Auto-segments any audio file into phrase-level parts, using the same
silence-detection principle as ffmpeg's `silencedetect` filter (noise
threshold in dBFS + a minimum pause duration) -- implemented directly over
decoded samples rather than shelling out to the `ffmpeg` binary, which
isn't installed in this project's dev environment or Docker image (PyAV
bundles the decoding libraries, not the CLI tool). Same specification,
same thresholds, no new system dependency.

No gists are ever generated here -- only timing. Output:
    seed_raw/segments/<name>.json  (gitignored; name = input file's stem)
        {"source": "<original filename>", "segments": [{"idx","start_ms","end_ms"}, ...]}

The app (app/lessons.py) uses this file for a lesson if present, so
dropping any audio file into AUDIO_DIR and running this tool makes it
browsable without touching content/lessons.json.

Usage: python tools/auto_segment.py <audio_file> [--noise-db -35] [--min-pause 0.35]
"""

import argparse
import json
import math
import os
import sys
from pathlib import Path

import av
import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))
from tools.word_split import _decode_mono_pcm  # noqa: E402 (tolerant of trailing decode errors)

BASE_DIR = Path(__file__).parent.parent
FRAME_MS = 20
NOISE_DB = -35
RETRY_NOISE_DB = -30
MIN_PAUSE_S = 0.35
MIN_SEGMENT_S = 1.5
MAX_SEGMENT_S = 12.0
MAX_SEGMENTS = 12


def _rms_db_per_frame(samples: np.ndarray, rate: int, frame_ms: int = FRAME_MS) -> np.ndarray:
    frame_len = max(1, int(rate * frame_ms / 1000))
    n_frames = len(samples) // frame_len
    db = np.empty(n_frames)
    for i in range(n_frames):
        frame = samples[i * frame_len:(i + 1) * frame_len]
        rms = math.sqrt(float(np.mean(frame.astype(np.float64) ** 2)))
        db[i] = 20 * math.log10(rms) if rms > 0 else -120.0
    return db


def _silence_periods(db: np.ndarray, frame_ms: int, noise_db: float, min_pause_s: float):
    """Mimics ffmpeg silencedetect: contiguous below-threshold runs at least
    min_pause_s long. Returns [(start_s, end_s), ...]."""
    min_frames = max(1, int(min_pause_s * 1000 / frame_ms))
    periods = []
    i, n = 0, len(db)
    while i < n:
        if db[i] < noise_db:
            j = i
            while j < n and db[j] < noise_db:
                j += 1
            if (j - i) >= min_frames:
                periods.append((i * frame_ms / 1000, j * frame_ms / 1000))
            i = j
        else:
            i += 1
    return periods


def _segments_from_silence(duration_s: float, silence_periods):
    segments = []
    cursor = 0.0
    for s, e in silence_periods:
        if s > cursor:
            segments.append((cursor, s))
        cursor = max(cursor, e)
    if cursor < duration_s:
        segments.append((cursor, duration_s))
    return segments


def _merge_short(segments, min_len=MIN_SEGMENT_S):
    if len(segments) <= 1:
        return segments
    merged = list(segments)
    changed = True
    while changed and len(merged) > 1:
        changed = False
        for i, (s, e) in enumerate(merged):
            if (e - s) < min_len:
                if i + 1 < len(merged):
                    ns, ne = merged[i + 1]
                    merged[i + 1] = (s, ne)
                    merged.pop(i)
                else:
                    ps, pe = merged[i - 1]
                    merged[i - 1] = (ps, e)
                    merged.pop(i)
                changed = True
                break
    return merged


def _split_long_segment(samples, rate, start_s, end_s, frame_ms=FRAME_MS):
    """Finds the best internal pause to split a too-long segment at: a
    detected silence period at -35dB, else -30dB, else the single quietest
    frame (always succeeds, so MAX_SEGMENT_S is never silently violated)."""
    lo, hi = int(start_s * rate), int(end_s * rate)
    sub = samples[lo:hi]
    db = _rms_db_per_frame(sub, rate, frame_ms)

    for noise_db in (NOISE_DB, RETRY_NOISE_DB):
        periods = _silence_periods(db, frame_ms, noise_db, MIN_PAUSE_S)
        # Ignore periods touching the very start/end -- splitting there is a no-op.
        periods = [p for p in periods if p[0] > 0.3 and p[1] < (end_s - start_s) - 0.3]
        if periods:
            best = max(periods, key=lambda p: p[1] - p[0])
            split_at = start_s + (best[0] + best[1]) / 2
            return split_at

    quiet_idx = int(np.argmin(db[len(db) // 10: -max(1, len(db) // 10)])) + len(db) // 10
    return start_s + quiet_idx * frame_ms / 1000


def _split_all_long(samples, rate, segments, max_len=MAX_SEGMENT_S):
    result = []
    for s, e in segments:
        if (e - s) <= max_len:
            result.append((s, e))
            continue
        split_at = _split_long_segment(samples, rate, s, e)
        result.extend(_split_all_long(samples, rate, [(s, split_at), (split_at, e)], max_len))
    return result


def _cap_segment_count(segments, max_segments=MAX_SEGMENTS):
    segments = list(segments)
    while len(segments) > max_segments:
        durations = [e - s for s, e in segments]
        pair_sums = [durations[i] + durations[i + 1] for i in range(len(segments) - 1)]
        i = int(np.argmin(pair_sums))
        segments[i] = (segments[i][0], segments[i + 1][1])
        segments.pop(i + 1)
    return segments


def auto_segment(audio_path: str, noise_db: float = NOISE_DB, min_pause_s: float = MIN_PAUSE_S) -> list[dict]:
    samples, rate = _decode_mono_pcm(audio_path)
    duration_s = len(samples) / rate

    db = _rms_db_per_frame(samples, rate)
    periods = _silence_periods(db, FRAME_MS, noise_db, min_pause_s)
    segments = _segments_from_silence(duration_s, periods)
    segments = _merge_short(segments)
    segments = _split_all_long(samples, rate, segments)
    segments = _cap_segment_count(segments)

    return [
        {"idx": i, "start_ms": round(s * 1000), "end_ms": round(e * 1000)}
        for i, (s, e) in enumerate(segments)
    ]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("audio_file")
    parser.add_argument("--noise-db", type=float, default=NOISE_DB)
    parser.add_argument("--min-pause", type=float, default=MIN_PAUSE_S)
    args = parser.parse_args()

    src = Path(args.audio_file)
    segments = auto_segment(str(src), args.noise_db, args.min_pause)

    out_dir = Path(os.environ.get("AUDIO_DIR", str(BASE_DIR / "seed_raw"))) / "segments"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{src.stem}.json"
    out_path.write_text(
        json.dumps({"source": src.name, "segments": segments}, indent=2), encoding="utf-8"
    )

    print(f"{len(segments)} segment(s) -> {out_path}")
    for seg in segments:
        print(f"  idx {seg['idx']}: {seg['start_ms']}ms - {seg['end_ms']}ms "
              f"({(seg['end_ms'] - seg['start_ms']) / 1000:.1f}s)")


if __name__ == "__main__":
    main()
