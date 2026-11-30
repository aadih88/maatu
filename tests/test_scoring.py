from app.scoring import diff_words


def test_all_words_matched():
    target = ["ನಾನು", "ಕನ್ನಡ", "ಮಾತನಾಡುತ್ತೇನೆ"]
    attempt = [{"text": w, "confidence": 0.9} for w in target]
    results = diff_words(target, attempt)
    assert [r["result"] for r in results] == ["matched", "matched", "matched"]


def test_missing_word_is_missed_when_no_leftover_attempt():
    target = ["ನಾನು", "ಕನ್ನಡ", "ಮಾತನಾಡುತ್ತೇನೆ"]
    attempt = [{"text": "ನಾನು", "confidence": 0.9}, {"text": "ಮಾತನಾಡುತ್ತೇನೆ", "confidence": 0.9}]
    results = diff_words(target, attempt)
    assert results[0]["result"] == "matched"
    assert results[1]["result"] == "missed"
    assert results[2]["result"] == "matched"


def test_low_confidence_leftover_is_not_recognised_not_missed():
    target = ["ನಾನು", "ಕನ್ನಡ"]
    attempt = [
        {"text": "ನಾನು", "confidence": 0.9},
        {"text": "garbled", "confidence": 0.1},
    ]
    results = diff_words(target, attempt)
    assert results[0]["result"] == "matched"
    assert results[1]["result"] == "not_recognised"


def test_asr_noise_on_correct_speech_still_counts_as_matched():
    # Reproduces an actual bug found 2026-11-30: re-transcribing the elder's
    # own ground-truth audio for "ನಾನು ಅಶವಕುಮಾರ್" came back as these two
    # strings -- ASR isn't perfectly consistent re-transcribing the same
    # correct speech in a different (isolated, context-free) clip. Exact
    # string matching marked both "missed" even though nothing was said
    # wrong. Fuzzy similarity must catch this.
    target = ["ನಾನು", "ಅಶವಕುಮಾರ್"]
    attempt = [
        {"text": "ಸೋನಾನು", "confidence": 0.78},
        {"text": "ಅಸೋಕುಮಾರ್ಡೆ", "confidence": 0.81},
    ]
    results = diff_words(target, attempt)
    assert [r["result"] for r in results] == ["matched", "matched"]


def test_genuinely_different_word_still_counts_as_missed():
    target = ["ನಾನು", "ಅಶವಕುಮಾರ್"]
    attempt = [
        {"text": "ಕಲೆದ", "confidence": 0.9},
        {"text": "ಹಾಗು", "confidence": 0.9},
    ]
    results = diff_words(target, attempt)
    assert [r["result"] for r in results] == ["missed", "missed"]


def test_never_outputs_a_score_or_grade_label():
    target = ["ನಾನು", "ಕನ್ನಡ"]
    attempt = [{"text": "ನಾನು", "confidence": 0.9}]
    results = diff_words(target, attempt)
    allowed = {"matched", "missed", "not_recognised"}
    assert all(r["result"] in allowed for r in results)
