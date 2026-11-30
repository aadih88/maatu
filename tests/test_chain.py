from app.chain import build_chain_pairs


def _word(id_, start, end, text="w"):
    return {"id": id_, "start_ms": start, "end_ms": end, "text_draft": text, "text_corrected": None}


def test_pair_count_is_n_minus_one():
    words = [_word(i, i * 1000, i * 1000 + 500, f"w{i}") for i in range(5)]
    pairs = build_chain_pairs(words)
    assert len(pairs) == 4


def test_padding_applied_both_sides():
    words = [_word(1, 1000, 1500, "a"), _word(2, 2000, 2500, "b")]
    pairs = build_chain_pairs(words, pad_ms=80)
    assert pairs[0]["start_ms"] == 1000 - 80
    assert pairs[0]["end_ms"] == 2500 + 80


def test_padding_clamped_at_zero():
    words = [_word(1, 20, 100, "a"), _word(2, 200, 300, "b")]
    pairs = build_chain_pairs(words, pad_ms=80)
    assert pairs[0]["start_ms"] == 0


def test_pair_text_is_the_two_words():
    words = [_word(1, 0, 100, "nānu"), _word(2, 100, 200, "kannaḍa")]
    pairs = build_chain_pairs(words)
    assert pairs[0]["text"] == "nānu kannaḍa"
    assert pairs[0]["word_ids"] == [1, 2]


def test_fewer_than_two_words_gives_no_pairs():
    assert build_chain_pairs([]) == []
    assert build_chain_pairs([_word(1, 0, 100)]) == []
