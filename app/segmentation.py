"""Phrase segmentation for the echo drill (F5): group words into phrases
using pause gaps already present in the word-timing data. No invented
boundaries -- a phrase break is just a gap between two words' real
timestamps larger than the threshold.

Phrases containing a word with an implausible duration are dropped
entirely (see timing_quality.py) -- their cut audio wouldn't match the
displayed text anyway, so offering them as a drill would mislead rather
than teach.
"""

from app.timing_quality import is_reliable

GAP_MS = 400


def build_phrases(words: list[dict], gap_ms: int = GAP_MS) -> list[dict]:
    if not words:
        return []

    groups: list[list[dict]] = [[words[0]]]
    for prev, w in zip(words, words[1:]):
        gap = w["start_ms"] - prev["end_ms"]
        if gap > gap_ms:
            groups.append([w])
        else:
            groups[-1].append(w)

    reliable_groups = [g for g in groups if all(is_reliable(w) for w in g)]

    phrases = []
    for i, group in enumerate(reliable_groups):
        phrases.append(
            {
                "phrase_idx": i,
                "start_ms": group[0]["start_ms"],
                "end_ms": group[-1]["end_ms"],
                "word_ids": [w["id"] for w in group],
                "text": " ".join(
                    (w["text_corrected"] or w["text_draft"] or "") for w in group
                ),
            }
        )
    return phrases
