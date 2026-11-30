"""S1/S2 spike: offline draft transcript + word-level timings for a Kannada clip.

Run once, by hand, outside the default Docker profile. Output is committed to
seed/ so the default profile only reads it, per SPEC section 4's "keyless trick".

Usage: python tools/align.py <audio_path> <output_json_path>
"""

import json
import sys

from faster_whisper import WhisperModel

MODEL_SIZE = "large-v3"


def transcribe(audio_path: str) -> dict:
    model = WhisperModel(MODEL_SIZE, device="cpu", compute_type="int8")
    segments, info = model.transcribe(
        audio_path,
        language="kn",
        word_timestamps=True,
        vad_filter=True,
    )

    words = []
    draft_text_parts = []
    for segment in segments:
        draft_text_parts.append(segment.text.strip())
        for word in segment.words or []:
            words.append(
                {
                    "text_draft": word.word.strip(),
                    "start_ms": round(word.start * 1000),
                    "end_ms": round(word.end * 1000),
                    "confidence": round(word.probability, 3),
                }
            )

    return {
        "model": f"faster-whisper/{MODEL_SIZE}",
        "language_detected": info.language,
        "language_probability": round(info.language_probability, 3),
        "draft_text": " ".join(draft_text_parts),
        "words": words,
    }


if __name__ == "__main__":
    audio_path, output_path = sys.argv[1], sys.argv[2]
    result = transcribe(audio_path)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"language_detected={result['language_detected']} "
          f"(p={result['language_probability']}), "
          f"{len(result['words'])} words -> {output_path}")
