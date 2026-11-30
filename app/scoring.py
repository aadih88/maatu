"""F5 echo-drill scorer.

Never grades. Marks each target word matched / missed / not_recognised --
never "correct", never a percentage (CLAUDE.md rule 4).

ASR (faster-whisper) is an optional, heavier dependency not in the default
profile's requirements.txt (SPEC section 4: heavy/gated models stay in
optional Compose profiles). If it is not installed, callers must fall back
to the side-by-side listening compare and say so explicitly -- this module
reports that rather than guessing a score.
"""

import difflib
import os
import re

LOW_CONFIDENCE = 0.5

# ASR is not perfectly consistent even transcribing the exact same audio
# twice in different contexts (confirmed empirically: re-transcribing an
# isolated 2-word clip gives characters that differ from the original
# full-clip pass, even though nothing was mispronounced). Exact string
# equality after normalization was therefore marking correctly-spoken
# attempts as "missed" every time. A similarity ratio instead: genuinely
# different words score ~0.0-0.15, ASR noise on the same word scores
# ~0.6-0.9 (see docs/decisions.md for the measurements behind this).
SIMILARITY_THRESHOLD = 0.6

_asr_checked = False
_asr_available = False
_model = None


def is_asr_available() -> bool:
    global _asr_checked, _asr_available
    if os.environ.get("MAATU_DISABLE_ASR"):
        return False
    if not _asr_checked:
        try:
            import faster_whisper  # noqa: F401

            _asr_available = True
        except ImportError:
            _asr_available = False
        _asr_checked = True
    return _asr_available


def _get_model():
    global _model
    if _model is None:
        from faster_whisper import WhisperModel

        device = os.environ.get("MAATU_ASR_DEVICE", "cpu")
        model_size = os.environ.get("MAATU_ASR_MODEL", "large-v3" if device == "cuda" else "medium")
        compute_type = "float16" if device == "cuda" else "int8"
        _model = WhisperModel(model_size, device=device, compute_type=compute_type)
    return _model


def transcribe_attempt(audio_path: str) -> list[dict]:
    """Returns [{"text":.., "confidence":..}, ...] for the learner's attempt."""
    model = _get_model()
    segments, _ = model.transcribe(audio_path, language="kn", word_timestamps=True)
    words = []
    for seg in segments:
        for w in seg.words or []:
            words.append({"text": w.word.strip(), "confidence": w.probability})
    return words


def _normalize(w: str) -> str:
    return re.sub(r"\W", "", w, flags=re.UNICODE).strip().lower()


def _similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def diff_words(target_words: list[str], attempt_words: list[dict]) -> list[dict]:
    """Align target words against the attempt; classify each target word.

    matched: an attempt word is similar enough (not necessarily byte-
        identical -- ASR isn't perfectly consistent even re-transcribing
        the same correct speech in a different context, see
        SIMILARITY_THRESHOLD above).
    not_recognised: an attempt word is there but low-confidence -- the
        system genuinely can't tell what was said, not that it's missing.
    missed: no sufficiently similar attempt word at all.
    """
    t_norm = [_normalize(w) for w in target_words]
    a_norm = [_normalize(w["text"]) for w in attempt_words]

    results = [{"text": w, "result": "missed"} for w in target_words]
    consumed_attempt_idx = set()

    # Greedy, left-to-right: for each target word, pick the best unconsumed
    # attempt word if it clears the similarity bar.
    for k, t in enumerate(t_norm):
        best_j, best_score = None, 0.0
        for j, a in enumerate(a_norm):
            if j in consumed_attempt_idx:
                continue
            score = _similarity(t, a)
            if score > best_score:
                best_j, best_score = j, score
        if best_j is not None and best_score >= SIMILARITY_THRESHOLD:
            results[k]["result"] = "matched"
            consumed_attempt_idx.add(best_j)

    # Any attempt words left over that are low-confidence suggest the
    # learner said *something* near an unmatched target word, but the
    # system isn't confident what -- that's "not_recognised", not "missed".
    leftover_low_conf = [
        j for j in range(len(attempt_words))
        if j not in consumed_attempt_idx and attempt_words[j]["confidence"] < LOW_CONFIDENCE
    ]
    leftover_iter = iter(leftover_low_conf)
    for r in results:
        if r["result"] == "missed" and next(leftover_iter, None) is not None:
            r["result"] = "not_recognised"

    return results


def score_attempt(audio_path: str, target_words: list[str]) -> dict:
    if not is_asr_available():
        return {"asr_available": False, "results": None}
    try:
        attempt_words = transcribe_attempt(audio_path)
    except Exception:
        return {"asr_available": False, "results": None}
    if not attempt_words:
        return {
            "asr_available": True,
            "results": [{"text": w, "result": "not_recognised"} for w in target_words],
        }
    return {"asr_available": True, "results": diff_words(target_words, attempt_words)}
