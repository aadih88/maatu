"""Strips leading and trailing silence from each real recording lessons.json
references, with ~150ms padding kept on each end. Writes to seed_raw/trimmed/
(gitignored, never committed -- CLAUDE.md rule 13); never touches or
overwrites the originals.

Uses the same objective, non-ASR silence-detection approach as
tools/word_split.py (short-time energy vs. a threshold) -- this finds where
the voice starts and stops, it does not know or guess what is said.

Usage: python tools/trim_audio.py
Reads every audio filename in content/lessons.json, trims each one found in
AUDIO_DIR (or seed_raw/ by default), reports before/after duration and
whether the generic threshold needed per-file tuning.
"""

import json
import os
import sys
from pathlib import Path

import av
import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))
from app import audio_cut  # noqa: E402
from tools.word_split import FRAME_MS, _decode_mono_pcm  # noqa: E402

BASE_DIR = Path(__file__).parent.parent
PAD_MS = 150
DEFAULT_THRESHOLD_RATIO = 0.08


def trim_bounds(path: str, threshold_ratio: float = DEFAULT_THRESHOLD_RATIO):
    samples, rate = _decode_mono_pcm(path)
    frame_len = int(rate * FRAME_MS / 1000)
    n_frames = len(samples) // frame_len
    if n_frames == 0:
        return None
    energies = np.array([
        np.sqrt(np.mean(samples[i * frame_len:(i + 1) * frame_len] ** 2))
        for i in range(n_frames)
    ])
    peak = energies.max()
    threshold = max(peak * threshold_ratio, 1e-4)
    voiced = np.where(energies > threshold)[0]
    if voiced.size == 0:
        return None
    duration_ms = int(len(samples) / rate * 1000)
    start_ms = int(max(0, voiced[0] * FRAME_MS - PAD_MS))
    end_ms = int(min(duration_ms, (voiced[-1] + 1) * FRAME_MS + PAD_MS))
    return start_ms, end_ms, duration_ms


def audio_dir() -> Path:
    return Path(os.environ.get("AUDIO_DIR", str(BASE_DIR / "seed_raw")))


def main():
    lessons_data = json.loads((BASE_DIR / "content" / "lessons.json").read_text(encoding="utf-8"))
    filenames = set()
    for lsn in lessons_data["lessons"]:
        filenames.update(lsn.get("audio", {}).values())
        if lsn.get("sentence"):
            filenames.update(lsn["sentence"].get("audio", {}).values())

    src_dir = audio_dir()
    out_dir = src_dir / "trimmed"
    out_dir.mkdir(parents=True, exist_ok=True)

    report = []
    for filename in sorted(filenames):
        src_path = src_dir / filename
        if not src_path.is_file():
            report.append({"file": filename, "status": "missing"})
            continue

        bounds = trim_bounds(str(src_path))
        if bounds is None:
            report.append({"file": filename, "status": "all-silence, skipped"})
            continue
        start_ms, end_ms, duration_ms = bounds

        out_name = Path(filename).stem + ".wav"
        out_path = out_dir / out_name
        audio_cut.cut_segment(str(src_path), str(out_path), start_ms, end_ms)

        report.append({
            "file": filename,
            "status": "trimmed",
            "original_ms": duration_ms,
            "trimmed_ms": end_ms - start_ms,
            "cut_from_start_ms": start_ms,
            "cut_from_end_ms": duration_ms - end_ms,
            "output": str(out_path.relative_to(BASE_DIR)),
        })

    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
