from app.chain import build_chain_pairs
from app.segmentation import build_phrases
from app.timing_quality import is_reliable


def _word(id_, start, end, text="w"):
    return {"id": id_, "start_ms": start, "end_ms": end, "text_draft": text, "text_corrected": None}


def test_is_reliable_flags_implausibly_long_word():
    assert is_reliable(_word(1, 0, 1000)) is True  # 1s, plausible
    assert is_reliable(_word(1, 0, 8820)) is False  # 8.82s, implausible


def test_chain_pairs_skip_any_pair_touching_an_unreliable_word():
    words = [
        _word(1, 0, 500, "a"),
        _word(2, 500, 1000, "b"),
        _word(3, 1000, 9820, "bad"),  # 8.82s -- implausible
        _word(4, 9820, 10320, "c"),
    ]
    pairs = build_chain_pairs(words)
    # pair (a,b) is fine; (b,bad) and (bad,c) must both be dropped
    texts = [p["text"] for p in pairs]
    assert "a b" in texts
    assert "b bad" not in texts
    assert "bad c" not in texts
    # surviving pair_idx values must still be sequential (0..n-1), matching
    # their array position, since the API looks units up by index
    assert [p["pair_idx"] for p in pairs] == list(range(len(pairs)))


def test_phrases_drop_any_group_containing_an_unreliable_word():
    words = [
        _word(1, 0, 500, "a"),
        _word(2, 500, 1000, "b"),  # same phrase as a (small gap)
        _word(3, 2000, 10820, "bad"),  # new phrase (big gap), implausible duration
        _word(4, 11200, 11700, "c"),  # same phrase as bad (small gap)
    ]
    phrases = build_phrases(words, gap_ms=400)
    texts = [p["text"] for p in phrases]
    assert "a b" in texts
    assert not any("bad" in t for t in texts)
    assert [p["phrase_idx"] for p in phrases] == list(range(len(phrases)))
