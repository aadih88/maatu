from app.listen_mode import group_pairs_by_phrase


def test_pairs_grouped_correctly_within_phrase():
    phrases = [
        {"phrase_idx": 0, "word_ids": [1, 2, 3]},
        {"phrase_idx": 1, "word_ids": [4]},
    ]
    pairs = [
        {"pair_idx": 0, "word_ids": [1, 2]},
        {"pair_idx": 1, "word_ids": [2, 3]},
        {"pair_idx": 2, "word_ids": [3, 4]},  # spans the phrase boundary
    ]
    grouped = group_pairs_by_phrase(phrases, pairs)
    assert [p["pair_idx"] for p in grouped[0]["pairs"]] == [0, 1]
    assert grouped[1]["pairs"] == []  # cross-boundary pair excluded from both


def test_preserves_phrase_fields():
    phrases = [{"phrase_idx": 0, "word_ids": [1, 2], "text": "a b", "start_ms": 0, "end_ms": 100}]
    pairs = [{"pair_idx": 0, "word_ids": [1, 2], "text": "a b"}]
    grouped = group_pairs_by_phrase(phrases, pairs)
    assert grouped[0]["text"] == "a b"
    assert grouped[0]["start_ms"] == 0
    assert len(grouped[0]["pairs"]) == 1


def test_empty_inputs():
    assert group_pairs_by_phrase([], []) == []
    assert group_pairs_by_phrase([{"phrase_idx": 0, "word_ids": [1]}], [])[0]["pairs"] == []
