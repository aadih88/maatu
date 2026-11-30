"""One-off: turn the Commons placeholder clip + its ASR draft into a seed/
recordings/ directory the app can load.

This is explicitly placeholder, non-family content (SPEC section 6) and the
word timings are an uncorrected ASR draft with a known ~1s systematic offset
(see docs/decisions.md) -- the app must label it as such, not present it as
verified. No spoken consent exists for this clip, so meta.json omits
"consent" entirely; this is used to exercise F2's no-consent-blocks-public
behaviour honestly, not faked.
"""

import json
import shutil
from pathlib import Path

import av
from indic_transliteration import sanscript

BASE_DIR = Path(__file__).parent.parent
RAW_DIR = BASE_DIR / "seed" / "raw"
OUT_DIR = BASE_DIR / "seed" / "recordings" / "ashok_kumar_placeholder"

ALIGN_JSON = RAW_DIR / "ashok_kumar_clip.align_vad.json"
AUDIO_SRC = RAW_DIR / "ashok_kumar_clip.wav"


def get_duration_s(path: Path) -> float:
    container = av.open(str(path))
    duration = float(container.duration) / 1_000_000  # av uses microseconds
    container.close()
    return duration


def romanize(text: str) -> str:
    if not text:
        return ""
    try:
        return sanscript.transliterate(text, sanscript.KANNADA, sanscript.ISO)
    except Exception:
        return ""


# Tried a -1000ms empirical shift (2026-11-29) based on "about a second off"
# feedback; never got a clean confirmation it actually helped, and later
# feedback said mismatch persists "throughout all echo and chain drill" --
# so the shift is reverted rather than left in as false confidence. The
# real fix is accurate per-word timing (tap-to-mark, or a real forced
# alignment setup), not another guessed offset. See docs/decisions.md.
OFFSET_MS = 0


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    align = json.loads(ALIGN_JSON.read_text(encoding="utf-8"))
    words_out = []
    for i, w in enumerate(align["words"]):
        start_ms = max(0, w["start_ms"] + OFFSET_MS)
        end_ms = max(start_ms + 1, w["end_ms"] + OFFSET_MS)
        words_out.append(
            {
                "idx": i,
                "start_ms": start_ms,
                "end_ms": end_ms,
                "text_draft": w["text_draft"],
                "text_corrected": None,
                "roman": romanize(w["text_draft"]),
            }
        )
    (OUT_DIR / "words.json").write_text(
        json.dumps(words_out, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    shutil.copy(AUDIO_SRC, OUT_DIR / "audio.wav")
    duration_s = get_duration_s(AUDIO_SRC)

    meta = {
        "title": "Prof. Ashok Kumar on editing Kannada Wikipedia (placeholder clip)",
        "family_name": "Placeholder (not a real family)",
        "speaker_name": "Prof. Ashok Kumar",
        "relation": "Not family - Wikimedia Commons speaker",
        "language": "kn",
        "dialect_note": None,
        "audio_file": "audio.wav",
        "duration_s": round(duration_s, 1),
        "is_placeholder": True,
        "placeholder_note": (
            "Non-family placeholder, used only until the founder's parent's "
            "clip is ready. Source: 'Kannada Wikipedian Prof. Ashok Kumar.ogg', "
            "Subhashish Panigrahi, Wikimedia Commons, 2013, CC BY-SA 3.0. "
            "Trimmed to the first 90s. Transcript is an uncorrected ASR draft "
            "(faster-whisper large-v3); word timings have a known ~1s "
            "systematic offset, confirmed by a by-ear check -- not verified, "
            "not for the public demo. No spoken consent exists for this "
            "clip (it is not a family recording), so it is intentionally "
            "left without a consent record."
        ),
        # No "consent" key: this recording has no consent record by design.
    }
    (OUT_DIR / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"wrote {OUT_DIR} ({len(words_out)} words, {duration_s:.1f}s)")


if __name__ == "__main__":
    main()
