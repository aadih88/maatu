import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from tools.import_mother_notes import mmss_to_ms, parse_notes


def test_mmss_to_ms():
    assert mmss_to_ms("00:12") == 12000
    assert mmss_to_ms("01:05") == 65000
    assert mmss_to_ms("not-a-time") is None


def test_parse_notes_full_line():
    text = "panchanga | 00:12-00:34 | gist: the date and the moon phase | roman: tithi, vaara"
    result = parse_notes(text)
    assert result["panchanga"] == [
        {"start_ms": 12000, "end_ms": 34000, "gist": "the date and the moon phase", "roman": "tithi, vaara", "idx": 0}
    ]


def test_parse_notes_missing_gist_shows_segment_number_only():
    text = "recipe | 00:05-00:20 |"
    result = parse_notes(text)
    seg = result["recipe"][0]
    assert seg["gist"] is None
    assert seg["roman"] is None
    assert seg["start_ms"] == 5000 and seg["end_ms"] == 20000
    assert seg["idx"] == 0


def test_parse_notes_skips_blank_and_comment_lines():
    text = "\n# a comment\npanchanga | 00:00-00:10 | gist: intro\n\n"
    result = parse_notes(text)
    assert len(result["panchanga"]) == 1


def test_parse_notes_groups_by_lesson_id():
    text = (
        "panchanga | 00:00-00:10 | gist: a\n"
        "panchanga | 00:10-00:20 | gist: b\n"
        "recipe | 00:00-00:15 | gist: c\n"
    )
    result = parse_notes(text)
    assert len(result["panchanga"]) == 2
    assert len(result["recipe"]) == 1
