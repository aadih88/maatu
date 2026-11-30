from app.segmentation import build_phrases


def _word(id_, start, end, text="w"):
    return {"id": id_, "start_ms": start, "end_ms": end, "text_draft": text, "text_corrected": None}


def test_single_phrase_when_no_big_gaps():
    words = [_word(1, 0, 100), _word(2, 150, 250), _word(3, 300, 400)]
    phrases = build_phrases(words, gap_ms=400)
    assert len(phrases) == 1
    assert phrases[0]["word_ids"] == [1, 2, 3]


def test_splits_on_large_gap():
    words = [_word(1, 0, 100), _word(2, 150, 250), _word(3, 2000, 2100)]
    phrases = build_phrases(words, gap_ms=400)
    assert len(phrases) == 2
    assert phrases[0]["word_ids"] == [1, 2]
    assert phrases[1]["word_ids"] == [3]


def test_empty_words_gives_no_phrases():
    assert build_phrases([]) == []
