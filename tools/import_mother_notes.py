"""Parses seed_raw/NOTES_mother.txt and writes the resulting segments into
content/lessons.json for the matching long_form lesson (panchanga, recipe).

Expected line format (one segment per line):
    <lesson_id> | mm:ss-mm:ss | gist: <english gist> | roman: <optional roman>

Blank lines and lines starting with # are ignored. A line missing the gist
or roman field just omits that field -- never invented (CLAUDE.md rule 1).
If NOTES_mother.txt is missing entirely, nothing is changed and the frontend
already falls back to showing segment numbers only.

Usage: python tools/import_mother_notes.py
"""

import json
import os
import re
import sys
from pathlib import Path

BASE_DIR = Path(__file__).parent.parent
LESSONS_PATH = BASE_DIR / "content" / "lessons.json"

TIME_RE = re.compile(r"^(\d{1,2}):(\d{2})-(\d{1,2}):(\d{2})$")


def mmss_to_ms(mmss: str) -> int | None:
    m = re.match(r"^(\d{1,2}):(\d{2})$", mmss.strip())
    if not m:
        return None
    minutes, seconds = int(m.group(1)), int(m.group(2))
    return (minutes * 60 + seconds) * 1000


def parse_line(line: str) -> dict | None:
    parts = [p.strip() for p in line.split("|")]
    if len(parts) < 2:
        return None
    lesson_id, time_range = parts[0], parts[1]

    time_match = re.match(r"^(\d{1,2}:\d{2})-(\d{1,2}:\d{2})$", time_range)
    if not time_match:
        return {"lesson_id": lesson_id, "start_ms": None, "end_ms": None, "gist": None, "roman": None}
    start_ms = mmss_to_ms(time_match.group(1))
    end_ms = mmss_to_ms(time_match.group(2))

    gist = None
    roman = None
    for field in parts[2:]:
        if field.lower().startswith("gist:"):
            raw_gist = field.split(":", 1)[1].strip()
            gist = raw_gist if raw_gist and raw_gist != "?" else None
        elif field.lower().startswith("roman:"):
            roman = field.split(":", 1)[1].strip() or None

    return {"lesson_id": lesson_id, "start_ms": start_ms, "end_ms": end_ms, "gist": gist, "roman": roman}


def parse_notes(text: str) -> dict[str, list[dict]]:
    by_lesson: dict[str, list[dict]] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parsed = parse_line(line)
        if parsed is None:
            continue
        lesson_id = parsed.pop("lesson_id")
        by_lesson.setdefault(lesson_id, []).append(parsed)
    for segments in by_lesson.values():
        for i, seg in enumerate(segments):
            seg["idx"] = i
    return by_lesson


def main():
    notes_path = Path(os.environ.get("AUDIO_DIR", str(BASE_DIR / "seed_raw"))) / "NOTES_mother.txt"
    if not notes_path.is_file():
        print(f"{notes_path} not found -- nothing to import. Segments stay as they are.")
        return

    by_lesson = parse_notes(notes_path.read_text(encoding="utf-8"))
    data = json.loads(LESSONS_PATH.read_text(encoding="utf-8"))

    updated = []
    for lesson in data["lessons"]:
        if lesson["id"] in by_lesson:
            lesson["segments"] = by_lesson[lesson["id"]]
            updated.append((lesson["id"], len(lesson["segments"])))

    LESSONS_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if updated:
        for lesson_id, n in updated:
            print(f"{lesson_id}: imported {n} segment(s)")
    else:
        print("NOTES_mother.txt had no lines matching a known lesson id (panchanga, recipe).")


if __name__ == "__main__":
    main()
