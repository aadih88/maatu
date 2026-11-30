import io
import json
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app import audio_cut, breakdown, chain, db, lessons, listen_mode, scoring, segmentation, timing_quality


class WordCorrection(BaseModel):
    text_corrected: str


class GlossaryFlag(BaseModel):
    recording_id: int
    word_text: str


class GlossaryMeaning(BaseModel):
    meaning_text: str

STATIC_DIR = Path(__file__).parent / "static"
SEED_ROOT = db.BASE_DIR / "seed"
ATTEMPTS_DIR = db.DATA_DIR / "attempts"
CHAIN_DIR = db.DATA_DIR / "chain"
CONSENT_DIR = db.DATA_DIR / "consent"
GLOSSARY_DIR = db.DATA_DIR / "glossary"
WORD_DIR = db.DATA_DIR / "word"

ATTEMPTS_DIR.mkdir(parents=True, exist_ok=True)
CHAIN_DIR.mkdir(parents=True, exist_ok=True)
CONSENT_DIR.mkdir(parents=True, exist_ok=True)
GLOSSARY_DIR.mkdir(parents=True, exist_ok=True)
WORD_DIR.mkdir(parents=True, exist_ok=True)

WORD_PAD_MS = 80

app = FastAPI(title="Maatu")


@app.on_event("startup")
def on_startup() -> None:
    conn = db.get_connection()
    db.init_schema(conn)
    db.load_seed_data(conn)
    conn.close()


# ---- Lessons (voice-first rebuild): text-only content in content/lessons.json,
# real audio resolved from AUDIO_DIR at request time. No database -- see
# app/lessons.py and docs/decisions.md (2026-11-30). ----

LESSON_CHAIN_DIR = db.DATA_DIR / "lesson_chain"
LESSON_CHAIN_DIR.mkdir(parents=True, exist_ok=True)


def _lesson_unit(lesson_id: str, key: str, unit: dict) -> dict:
    words = unit.get("words", [])
    chain_input = lessons.chain_words(words)
    pairs = chain.build_chain_pairs(chain_input)
    phrase_view = [{"phrase_idx": 0, "word_ids": [w["id"] for w in chain_input]}]
    return {
        "key": key,
        "kannada": unit["kannada"],
        "roman": unit["roman"],
        "meaning_en": unit.get("meaning_en"),
        "meaning_hi": unit.get("meaning_hi"),
        "words": words,
        "audio": unit["audio"],
        "chain_pairs": pairs,
        "listen_mode": listen_mode.group_pairs_by_phrase(phrase_view, pairs),
    }


def _lesson_detail(lesson: dict) -> dict:
    units = []
    if lesson["type"] == "phrase":
        units.append(_lesson_unit(lesson["id"], "main", lesson))
        if lesson.get("sentence"):
            units.append(_lesson_unit(lesson["id"], "sentence", lesson["sentence"]))
    return {
        "id": lesson["id"],
        "order": lesson["order"],
        "speaker": lesson["speaker"],
        "speaker_info": lesson.get("speaker_info", {}),
        "type": lesson["type"],
        "category": lesson["category"],
        "title": lesson["title"],
        "description": lesson["description"],
        "units": units,
        "audio": lesson.get("audio", {}),
        "segments": lesson.get("segments", []),
    }


@app.get("/api/lessons")
def api_list_lessons():
    return [
        {
            "id": lsn["id"],
            "order": lsn["order"],
            "speaker": lsn["speaker"],
            "type": lsn["type"],
            "category": lsn["category"],
            "title": lsn["title"],
            "description": lsn["description"],
            "kannada": lsn.get("kannada"),
            "roman": lsn.get("roman"),
            "has_audio": any(a["available"] for a in lsn.get("audio", {}).values()),
        }
        for lsn in lessons.list_lessons()
    ]


@app.get("/api/lessons/{lesson_id}")
def api_get_lesson(lesson_id: str):
    lesson = lessons.get_lesson(lesson_id)
    if not lesson:
        raise HTTPException(status_code=404, detail="Lesson not found")
    return _lesson_detail(lesson)


def _serve_lesson_audio(lesson_id: str, unit_key: str, kind: str):
    lesson = lessons.get_lesson(lesson_id)
    if not lesson:
        raise HTTPException(status_code=404, detail="Lesson not found")
    unit = lesson if unit_key == "main" else lesson.get("sentence")
    if not unit:
        raise HTTPException(status_code=404, detail="Unit not found")
    field = unit.get("audio", {}).get(kind)
    if not field:
        raise HTTPException(status_code=404, detail="Unknown audio kind")
    path = lessons.resolve_audio(field["filename"])
    if not path:
        raise HTTPException(status_code=404, detail=lessons.MISSING_AUDIO_MESSAGE)
    return FileResponse(path, media_type=lessons.content_type_for(field["filename"]))


@app.get("/api/lessons/{lesson_id}/audio/{kind}")
def api_lesson_audio(lesson_id: str, kind: str):
    return _serve_lesson_audio(lesson_id, "main", kind)


@app.get("/api/lessons/{lesson_id}/sentence/audio/{kind}")
def api_lesson_sentence_audio(lesson_id: str, kind: str):
    return _serve_lesson_audio(lesson_id, "sentence", kind)


@app.get("/api/lessons/{lesson_id}/long_audio")
def api_lesson_long_audio(lesson_id: str):
    lesson = lessons.get_lesson(lesson_id)
    if not lesson:
        raise HTTPException(status_code=404, detail="Lesson not found")
    field = lesson.get("audio", {}).get("full")
    if not field:
        raise HTTPException(status_code=404, detail="Unknown audio kind")
    path = lessons.resolve_audio(field["filename"])
    if not path:
        raise HTTPException(status_code=404, detail=lessons.MISSING_AUDIO_MESSAGE)
    return FileResponse(path, media_type=lessons.content_type_for(field["filename"]))


LONG_FORM_SEGMENT_DIR = db.DATA_DIR / "long_form_segment"
LONG_FORM_SEGMENT_DIR.mkdir(parents=True, exist_ok=True)


@app.get("/api/lessons/{lesson_id}/segment/{idx}.wav")
def api_lesson_segment_audio(lesson_id: str, idx: int):
    lesson = lessons.get_lesson(lesson_id)
    if not lesson:
        raise HTTPException(status_code=404, detail="Lesson not found")
    segments = lesson.get("segments", [])
    if idx < 0 or idx >= len(segments):
        raise HTTPException(status_code=404, detail="Segment not found")
    segment = segments[idx]
    if segment.get("start_ms") is None or segment.get("end_ms") is None:
        raise HTTPException(status_code=422, detail="This segment has no timing yet")

    field = lesson.get("audio", {}).get("full")
    src_path = lessons.resolve_audio(field["filename"] if field else None)
    if not src_path:
        raise HTTPException(status_code=404, detail=lessons.MISSING_AUDIO_MESSAGE)

    cache_dir = LONG_FORM_SEGMENT_DIR / lesson_id
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path = cache_dir / f"{idx}.wav"
    if not cache_path.exists():
        audio_cut.cut_segment(str(src_path), str(cache_path), segment["start_ms"], segment["end_ms"])
    return FileResponse(cache_path, media_type="audio/wav")


def _lesson_chain_pair_audio(lesson_id: str, unit_key: str, pair_idx: int):
    lesson = lessons.get_lesson(lesson_id)
    if not lesson:
        raise HTTPException(status_code=404, detail="Lesson not found")
    unit = lesson if unit_key == "main" else lesson.get("sentence")
    if not unit:
        raise HTTPException(status_code=404, detail="Unit not found")

    chain_input = lessons.chain_words(unit.get("words", []))
    pairs = chain.build_chain_pairs(chain_input)
    if pair_idx < 0 or pair_idx >= len(pairs):
        raise HTTPException(status_code=404, detail="Chain pair not found")
    pair = pairs[pair_idx]

    phrase_field = unit.get("audio", {}).get("phrase")
    src_path = lessons.resolve_audio(phrase_field["filename"] if phrase_field else None)
    if not src_path:
        raise HTTPException(status_code=404, detail=lessons.MISSING_AUDIO_MESSAGE)

    cache_dir = LESSON_CHAIN_DIR / lesson_id / unit_key
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path = cache_dir / f"{pair_idx}.wav"
    if not cache_path.exists():
        audio_cut.cut_segment(str(src_path), str(cache_path), pair["start_ms"], pair["end_ms"])
    return FileResponse(cache_path, media_type="audio/wav")


@app.get("/api/lessons/{lesson_id}/chain/{pair_idx}.wav")
def api_lesson_chain_audio(lesson_id: str, pair_idx: int):
    return _lesson_chain_pair_audio(lesson_id, "main", pair_idx)


@app.get("/api/lessons/{lesson_id}/sentence/chain/{pair_idx}.wav")
def api_lesson_sentence_chain_audio(lesson_id: str, pair_idx: int):
    return _lesson_chain_pair_audio(lesson_id, "sentence", pair_idx)


@app.post("/api/lessons/{lesson_id}/attempt")
async def api_lesson_attempt(
    lesson_id: str,
    unit: str = Form("main"),
    audio: UploadFile = File(...),
):
    lesson = lessons.get_lesson(lesson_id)
    if not lesson:
        raise HTTPException(status_code=404, detail="Lesson not found")
    target_unit = lesson if unit == "main" else lesson.get("sentence")
    if not target_unit:
        raise HTTPException(status_code=404, detail="Unit not found")
    target_words = [w["kannada"] for w in target_unit.get("words", [])]

    suffix = Path(audio.filename or "attempt.webm").suffix or ".webm"
    attempt_path = ATTEMPTS_DIR / f"lesson_{lesson_id}_{unit}_{int(time.time() * 1000)}{suffix}"
    attempt_path.write_bytes(await audio.read())

    score = await run_in_threadpool(scoring.score_attempt, str(attempt_path), target_words)
    return {"asr_available": score["asr_available"], "results": score["results"]}


# ---- F7-equivalent for the lesson model: consent, export, delete ----
# No DB here (lessons.json + AUDIO_DIR is the whole model), so these are
# necessarily minimal, but genuinely functional, not just asserted text.


@app.get("/api/speakers/{speaker_id}/consent_audio")
def api_speaker_consent_audio(speaker_id: str):
    data = lessons.load_raw()
    speaker = data["speakers"].get(speaker_id)
    if not speaker:
        raise HTTPException(status_code=404, detail="Speaker not found")
    filename = speaker.get("consent_audio")
    path = lessons.resolve_audio(filename)
    if not path:
        raise HTTPException(status_code=404, detail=lessons.MISSING_AUDIO_MESSAGE)
    return FileResponse(path, media_type=lessons.content_type_for(filename))


@app.get("/api/lessons/{lesson_id}/export.json")
def api_export_lesson(lesson_id: str):
    lesson = lessons.get_lesson(lesson_id)
    if not lesson:
        raise HTTPException(status_code=404, detail="Lesson not found")
    # Text/metadata only -- never the audio bytes (CLAUDE.md rule 13).
    exportable = {k: v for k, v in lesson.items() if k != "speaker_info"}
    return StreamingResponse(
        iter([json.dumps(exportable, indent=2, ensure_ascii=False)]),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{lesson_id}.json"'},
    )


@app.delete("/api/own-recordings/{stem}")
def api_delete_own_recording(stem: str):
    """"Deletes" a try-your-own-voice lesson. AUDIO_DIR is mounted
    read-only at run time (CLAUDE.md rule 13), so the app can never remove
    the learner's segments file or audio there -- this permanently hides
    the lesson from the library instead, tracked in the app's own writable
    data dir. The learner's own files are untouched and still theirs to
    delete directly if they want to."""
    path = lessons.audio_dir() / "segments" / f"{stem}.json"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Nothing to delete")
    lessons.hide_own_recording(stem)
    return {"deleted": True}


def _seed_url(abs_path: str) -> str:
    rel = Path(abs_path).relative_to(SEED_ROOT)
    return f"/media/seed/{rel.as_posix()}"


def _consent_info(row) -> dict:
    has_consent = row["consent_scope"] is not None and row["withdrawn_at"] is None
    return {
        "has_consent": has_consent,
        "scope": row["consent_scope"] if has_consent else None,
        "is_public_consented": has_consent and row["consent_scope"] == "public",
    }


@app.get("/api/recordings")
def list_recordings(public: bool = False):
    conn = db.get_connection()
    rows = conn.execute(
        """
        SELECT r.id, r.title, r.duration_s, r.language, r.is_placeholder, r.placeholder_note,
               s.name AS speaker_name, s.relation,
               c.scope AS consent_scope, c.withdrawn_at
        FROM recording r
        JOIN speaker s ON s.id = r.speaker_id
        LEFT JOIN consent c ON c.id = r.consent_id
        ORDER BY r.created_at
        """
    ).fetchall()
    conn.close()

    result = []
    for r in rows:
        consent = _consent_info(r)
        playable = consent["is_public_consented"] if public else True
        result.append(
            {
                "id": r["id"],
                "title": r["title"],
                "duration_s": r["duration_s"],
                "language": r["language"],
                "speaker_name": r["speaker_name"],
                "relation": r["relation"],
                "is_placeholder": bool(r["is_placeholder"]),
                "placeholder_note": r["placeholder_note"],
                "consent": consent,
                "playable": playable,
            }
        )
    return result


@app.get("/api/recordings/{recording_id}")
def get_recording(recording_id: int, public: bool = False):
    conn = db.get_connection()
    r = conn.execute(
        """
        SELECT r.*, s.name AS speaker_name, s.relation,
               c.scope AS consent_scope, c.withdrawn_at
        FROM recording r
        JOIN speaker s ON s.id = r.speaker_id
        LEFT JOIN consent c ON c.id = r.consent_id
        WHERE r.id = ?
        """,
        (recording_id,),
    ).fetchone()
    if not r:
        conn.close()
        raise HTTPException(status_code=404, detail="Recording not found")

    consent = _consent_info(r)
    if public and not consent["is_public_consented"]:
        conn.close()
        raise HTTPException(
            status_code=403,
            detail="Not available in public demo mode (no recorded consent for public use).",
        )

    words = conn.execute(
        "SELECT * FROM word WHERE recording_id = ? ORDER BY idx", (recording_id,)
    ).fetchall()
    attempt_counts = conn.execute(
        "SELECT kind, COUNT(*) AS n, COUNT(DISTINCT unit_ref) AS units "
        "FROM attempt WHERE recording_id = ? GROUP BY kind",
        (recording_id,),
    ).fetchall()
    glossary_rows = conn.execute(
        "SELECT * FROM glossary WHERE recording_id = ?", (recording_id,)
    ).fetchall()
    conn.close()

    counts_by_kind = {row["kind"]: row for row in attempt_counts}
    words_corrected = sum(1 for w in words if w["text_corrected"])
    glossary_by_text = {}
    for g in glossary_rows:
        glossary_by_text[g["word_text"]] = {
            "id": g["id"],
            "meaning_text": g["meaning_text"],
            "meaning_audio_url": f"/media/glossary/{Path(g['meaning_audio_path']).name}"
            if g["meaning_audio_path"]
            else None,
        }

    word_dicts = [
        {
            "id": w["id"],
            "idx": w["idx"],
            "start_ms": w["start_ms"],
            "end_ms": w["end_ms"],
            "text_draft": w["text_draft"],
            "text_corrected": w["text_corrected"],
            "roman": w["roman"],
        }
        for w in words
    ]

    phrases = segmentation.build_phrases(word_dicts)
    chain_pairs = chain.build_chain_pairs(word_dicts)
    phrase_idx_by_word_id = {}
    for p in phrases:
        for wid in p["word_ids"]:
            phrase_idx_by_word_id[wid] = p["phrase_idx"]

    for wd in word_dicts:
        text = wd["text_corrected"] or wd["text_draft"] or ""
        wd["is_reliable"] = timing_quality.is_reliable(wd)
        wd["breakdown"] = breakdown.break_down_word(text)
        wd["phrase_idx"] = phrase_idx_by_word_id.get(wd["id"])
        wd["glossary"] = glossary_by_text.get(text)

    return {
        "id": r["id"],
        "title": r["title"],
        "speaker_id": r["speaker_id"],
        "speaker_name": r["speaker_name"],
        "relation": r["relation"],
        "language": r["language"],
        "duration_s": r["duration_s"],
        "is_placeholder": bool(r["is_placeholder"]),
        "placeholder_note": r["placeholder_note"],
        "consent": consent,
        "audio_url": _seed_url(r["audio_path"]),
        "words": word_dicts,
        "phrases": phrases,
        "chain_pairs": chain_pairs,
        "listen_mode": listen_mode.group_pairs_by_phrase(phrases, chain_pairs),
        "asr_available": scoring.is_asr_available(),
        "stats": {
            "words_total": len(word_dicts),
            "words_corrected": words_corrected,
            "echo_attempts": counts_by_kind["echo"]["n"] if "echo" in counts_by_kind else 0,
            "echo_phrases_practiced": counts_by_kind["echo"]["units"] if "echo" in counts_by_kind else 0,
            "chain_attempts": counts_by_kind["chain"]["n"] if "chain" in counts_by_kind else 0,
            "chain_pairs_practiced": counts_by_kind["chain"]["units"] if "chain" in counts_by_kind else 0,
        },
    }


@app.put("/api/words/{word_id}")
def correct_word(word_id: int, body: WordCorrection):
    conn = db.get_connection()
    existing = conn.execute("SELECT id FROM word WHERE id = ?", (word_id,)).fetchone()
    if not existing:
        conn.close()
        raise HTTPException(status_code=404, detail="Word not found")
    # Only text_corrected is ever written here -- start_ms/end_ms are untouched,
    # so a correction can never change a word's time span (SPEC F4).
    conn.execute(
        "UPDATE word SET text_corrected = ? WHERE id = ?",
        (body.text_corrected, word_id),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM word WHERE id = ?", (word_id,)).fetchone()
    conn.close()
    return {
        "id": row["id"],
        "idx": row["idx"],
        "start_ms": row["start_ms"],
        "end_ms": row["end_ms"],
        "text_draft": row["text_draft"],
        "text_corrected": row["text_corrected"],
        "roman": row["roman"],
    }


def _get_word_dicts(conn, recording_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM word WHERE recording_id = ? ORDER BY idx", (recording_id,)
    ).fetchall()
    return [
        {
            "id": w["id"],
            "idx": w["idx"],
            "start_ms": w["start_ms"],
            "end_ms": w["end_ms"],
            "text_draft": w["text_draft"],
            "text_corrected": w["text_corrected"],
        }
        for w in rows
    ]


def _word_text(w: dict) -> str:
    return w["text_corrected"] or w["text_draft"] or ""


@app.post("/api/attempts")
async def create_attempt(
    recording_id: int = Form(...),
    kind: str = Form(...),
    unit_ref: str = Form(...),
    audio: UploadFile = File(...),
):
    if kind not in ("echo", "chain", "word"):
        raise HTTPException(status_code=400, detail="kind must be 'echo', 'chain', or 'word'")

    conn = db.get_connection()
    recording = conn.execute(
        "SELECT id FROM recording WHERE id = ?", (recording_id,)
    ).fetchone()
    if not recording:
        conn.close()
        raise HTTPException(status_code=404, detail="Recording not found")

    word_dicts = _get_word_dicts(conn, recording_id)

    id_to_word = {w["id"]: w for w in word_dicts}
    if kind == "echo":
        phrases = segmentation.build_phrases(word_dicts)
        try:
            unit = phrases[int(unit_ref)]
        except (ValueError, IndexError):
            conn.close()
            raise HTTPException(status_code=404, detail="Phrase not found")
        target_words = [_word_text(id_to_word[wid]) for wid in unit["word_ids"]]
    elif kind == "chain":
        pairs = chain.build_chain_pairs(word_dicts)
        try:
            unit = pairs[int(unit_ref)]
        except (ValueError, IndexError):
            conn.close()
            raise HTTPException(status_code=404, detail="Chain pair not found")
        target_words = [_word_text(id_to_word[wid]) for wid in unit["word_ids"]]
    else:
        try:
            word = id_to_word[int(unit_ref)]
        except (ValueError, KeyError):
            conn.close()
            raise HTTPException(status_code=404, detail="Word not found")
        target_words = [_word_text(word)]

    suffix = Path(audio.filename or "attempt.webm").suffix or ".webm"
    attempt_filename = f"{recording_id}_{kind}_{unit_ref}_{int(time.time() * 1000)}{suffix}"
    attempt_path = ATTEMPTS_DIR / attempt_filename
    attempt_path.write_bytes(await audio.read())

    # ASR inference is a slow, synchronous, CPU-bound call -- run it off the
    # event loop so the server stays responsive to other requests while it runs.
    score = await run_in_threadpool(scoring.score_attempt, str(attempt_path), target_words)

    result_json = json.dumps(score, ensure_ascii=False)
    created_at = datetime.now(timezone.utc).isoformat()
    attempt_id = conn.execute(
        "INSERT INTO attempt (recording_id, kind, unit_ref, audio_path, result_json, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (recording_id, kind, unit_ref, str(attempt_path), result_json, created_at),
    ).lastrowid
    conn.commit()
    conn.close()

    return {
        "id": attempt_id,
        "asr_available": score["asr_available"],
        "results": score["results"],
    }


@app.get("/api/phrase/{recording_id}/{phrase_idx}.wav")
def get_phrase_audio(recording_id: int, phrase_idx: int):
    conn = db.get_connection()
    recording = conn.execute(
        "SELECT audio_path FROM recording WHERE id = ?", (recording_id,)
    ).fetchone()
    if not recording:
        conn.close()
        raise HTTPException(status_code=404, detail="Recording not found")
    word_dicts = _get_word_dicts(conn, recording_id)
    conn.close()

    phrases = segmentation.build_phrases(word_dicts)
    if phrase_idx < 0 or phrase_idx >= len(phrases):
        raise HTTPException(status_code=404, detail="Phrase not found")
    phrase = phrases[phrase_idx]

    cache_dir = db.DATA_DIR / "phrase" / str(recording_id)
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path = cache_dir / f"{phrase_idx}.wav"
    if not cache_path.exists():
        audio_cut.cut_segment(
            recording["audio_path"], str(cache_path), phrase["start_ms"], phrase["end_ms"]
        )
    return FileResponse(cache_path, media_type="audio/wav")


@app.get("/api/chain/{recording_id}/{pair_idx}.wav")
def get_chain_pair_audio(recording_id: int, pair_idx: int):
    conn = db.get_connection()
    recording = conn.execute(
        "SELECT audio_path FROM recording WHERE id = ?", (recording_id,)
    ).fetchone()
    if not recording:
        conn.close()
        raise HTTPException(status_code=404, detail="Recording not found")
    word_dicts = _get_word_dicts(conn, recording_id)
    conn.close()

    pairs = chain.build_chain_pairs(word_dicts)
    if pair_idx < 0 or pair_idx >= len(pairs):
        raise HTTPException(status_code=404, detail="Chain pair not found")
    pair = pairs[pair_idx]

    cache_dir = CHAIN_DIR / str(recording_id)
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path = cache_dir / f"{pair_idx}.wav"
    if not cache_path.exists():
        audio_cut.cut_segment(
            recording["audio_path"], str(cache_path), pair["start_ms"], pair["end_ms"]
        )
    return FileResponse(cache_path, media_type="audio/wav")


@app.get("/api/word/{recording_id}/{word_id}.wav")
def get_word_audio(recording_id: int, word_id: int):
    conn = db.get_connection()
    recording = conn.execute(
        "SELECT audio_path FROM recording WHERE id = ?", (recording_id,)
    ).fetchone()
    if not recording:
        conn.close()
        raise HTTPException(status_code=404, detail="Recording not found")
    word = conn.execute(
        "SELECT * FROM word WHERE id = ? AND recording_id = ?", (word_id, recording_id)
    ).fetchone()
    conn.close()
    if not word:
        raise HTTPException(status_code=404, detail="Word not found")
    if not timing_quality.is_reliable(word):
        raise HTTPException(
            status_code=422,
            detail="This word's timing looks unreliable (implausible duration), so an "
            "isolated cut would not match the displayed word.",
        )

    cache_dir = WORD_DIR / str(recording_id)
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path = cache_dir / f"{word_id}.wav"
    if not cache_path.exists():
        audio_cut.cut_segment(
            recording["audio_path"],
            str(cache_path),
            max(0, word["start_ms"] - WORD_PAD_MS),
            word["end_ms"] + WORD_PAD_MS,
        )
    return FileResponse(cache_path, media_type="audio/wav")


# ---- Glossary: "I don't know this word" + meanings (never invented -- a

# typed entry from the learner, or a short voice clip the parent records) ----


@app.post("/api/glossary")
def flag_glossary_word(body: GlossaryFlag):
    conn = db.get_connection()
    recording = conn.execute(
        "SELECT id FROM recording WHERE id = ?", (body.recording_id,)
    ).fetchone()
    if not recording:
        conn.close()
        raise HTTPException(status_code=404, detail="Recording not found")

    existing = conn.execute(
        "SELECT * FROM glossary WHERE recording_id = ? AND word_text = ?",
        (body.recording_id, body.word_text),
    ).fetchone()
    if existing:
        row = existing
    else:
        entry_id = conn.execute(
            "INSERT INTO glossary (word_text, recording_id, meaning_text, meaning_audio_path, created_at) "
            "VALUES (?, ?, NULL, NULL, ?)",
            (body.word_text, body.recording_id, datetime.now(timezone.utc).isoformat()),
        ).lastrowid
        conn.commit()
        row = conn.execute("SELECT * FROM glossary WHERE id = ?", (entry_id,)).fetchone()
    conn.close()
    return {
        "id": row["id"],
        "word_text": row["word_text"],
        "recording_id": row["recording_id"],
        "meaning_text": row["meaning_text"],
        "meaning_audio_url": f"/media/glossary/{Path(row['meaning_audio_path']).name}"
        if row["meaning_audio_path"]
        else None,
    }


@app.get("/api/glossary/{recording_id}")
def list_glossary(recording_id: int):
    conn = db.get_connection()
    rows = conn.execute(
        "SELECT * FROM glossary WHERE recording_id = ? ORDER BY created_at", (recording_id,)
    ).fetchall()
    conn.close()
    return [
        {
            "id": row["id"],
            "word_text": row["word_text"],
            "recording_id": row["recording_id"],
            "meaning_text": row["meaning_text"],
            "meaning_audio_url": f"/media/glossary/{Path(row['meaning_audio_path']).name}"
            if row["meaning_audio_path"]
            else None,
        }
        for row in rows
    ]


@app.put("/api/glossary/{entry_id}/meaning")
def set_glossary_meaning_text(entry_id: int, body: GlossaryMeaning):
    conn = db.get_connection()
    existing = conn.execute("SELECT id FROM glossary WHERE id = ?", (entry_id,)).fetchone()
    if not existing:
        conn.close()
        raise HTTPException(status_code=404, detail="Glossary entry not found")
    conn.execute(
        "UPDATE glossary SET meaning_text = ? WHERE id = ?", (body.meaning_text, entry_id)
    )
    conn.commit()
    conn.close()
    return {"id": entry_id, "meaning_text": body.meaning_text}


@app.post("/api/glossary/{entry_id}/meaning-audio")
async def set_glossary_meaning_audio(entry_id: int, audio: UploadFile = File(...)):
    conn = db.get_connection()
    existing = conn.execute("SELECT id FROM glossary WHERE id = ?", (entry_id,)).fetchone()
    if not existing:
        conn.close()
        raise HTTPException(status_code=404, detail="Glossary entry not found")

    suffix = Path(audio.filename or "meaning.webm").suffix or ".webm"
    filename = f"{entry_id}_{int(time.time() * 1000)}{suffix}"
    path = GLOSSARY_DIR / filename
    path.write_bytes(await audio.read())

    conn.execute("UPDATE glossary SET meaning_audio_path = ? WHERE id = ?", (str(path), entry_id))
    conn.commit()
    conn.close()
    return {"id": entry_id, "meaning_audio_url": f"/media/glossary/{filename}"}


@app.delete("/api/glossary/{entry_id}")
def delete_glossary_entry(entry_id: int):
    conn = db.get_connection()
    existing = conn.execute("SELECT * FROM glossary WHERE id = ?", (entry_id,)).fetchone()
    if not existing:
        conn.close()
        raise HTTPException(status_code=404, detail="Glossary entry not found")
    if existing["meaning_audio_path"]:
        p = Path(existing["meaning_audio_path"])
        if p.exists() and GLOSSARY_DIR in p.parents:
            p.unlink()
    conn.execute("DELETE FROM glossary WHERE id = ?", (entry_id,))
    conn.commit()
    conn.close()
    return {"deleted": True}


@app.get("/api/recordings/{recording_id}/export")
def export_recording_words(recording_id: int):
    conn = db.get_connection()
    r = conn.execute("SELECT id, title FROM recording WHERE id = ?", (recording_id,)).fetchone()
    if not r:
        conn.close()
        raise HTTPException(status_code=404, detail="Recording not found")
    words = conn.execute(
        "SELECT idx, start_ms, end_ms, text_draft, text_corrected FROM word "
        "WHERE recording_id = ? ORDER BY idx",
        (recording_id,),
    ).fetchall()
    conn.close()
    return {
        "recording_id": r["id"],
        "title": r["title"],
        "words": [dict(w) for w in words],
    }


@app.post("/api/consent")
async def create_consent(
    speaker_id: int = Form(...),
    date: str = Form(...),
    scope: str = Form(...),
    recording_id: int | None = Form(None),
    audio: UploadFile = File(...),
):
    if scope not in ("private", "public"):
        raise HTTPException(status_code=400, detail="scope must be 'private' or 'public'")

    conn = db.get_connection()
    speaker = conn.execute("SELECT id FROM speaker WHERE id = ?", (speaker_id,)).fetchone()
    if not speaker:
        conn.close()
        raise HTTPException(status_code=404, detail="Speaker not found")

    suffix = Path(audio.filename or "consent.webm").suffix or ".webm"
    consent_filename = f"{speaker_id}_{int(time.time() * 1000)}{suffix}"
    consent_path = CONSENT_DIR / consent_filename
    consent_path.write_bytes(await audio.read())

    consent_id = conn.execute(
        "INSERT INTO consent (speaker_id, date, scope, audio_path, withdrawn_at) "
        "VALUES (?, ?, ?, ?, NULL)",
        (speaker_id, date, scope, str(consent_path)),
    ).lastrowid

    if recording_id is not None:
        recording = conn.execute(
            "SELECT id FROM recording WHERE id = ?", (recording_id,)
        ).fetchone()
        if not recording:
            conn.close()
            raise HTTPException(status_code=404, detail="Recording not found")
        conn.execute(
            "UPDATE recording SET consent_id = ? WHERE id = ?", (consent_id, recording_id)
        )

    conn.commit()
    conn.close()
    return {"id": consent_id, "speaker_id": speaker_id, "date": date, "scope": scope}


@app.delete("/api/recordings/{recording_id}")
def delete_recording(recording_id: int):
    conn = db.get_connection()
    recording = conn.execute(
        "SELECT * FROM recording WHERE id = ?", (recording_id,)
    ).fetchone()
    if not recording:
        conn.close()
        raise HTTPException(status_code=404, detail="Recording not found")

    # Runtime-created files (attempts, cached chain cuts, consent audio) are
    # actually deleted. Seed-sourced audio/transcript stay on disk as
    # git-tracked source but become permanently inaccessible via the app
    # (see the deletion_log tombstone check in db.load_seed_data) -- SPEC F7
    # is read as "removed from the archive", not "rewrite git history".
    attempts = conn.execute(
        "SELECT audio_path FROM attempt WHERE recording_id = ?", (recording_id,)
    ).fetchall()
    for a in attempts:
        p = Path(a["audio_path"])
        if p.exists() and ATTEMPTS_DIR in p.parents:
            p.unlink()
    conn.execute("DELETE FROM attempt WHERE recording_id = ?", (recording_id,))

    chain_cache = CHAIN_DIR / str(recording_id)
    if chain_cache.exists():
        for f in chain_cache.iterdir():
            f.unlink()
        chain_cache.rmdir()

    phrase_cache = db.DATA_DIR / "phrase" / str(recording_id)
    if phrase_cache.exists():
        for f in phrase_cache.iterdir():
            f.unlink()
        phrase_cache.rmdir()

    word_cache = WORD_DIR / str(recording_id)
    if word_cache.exists():
        for f in word_cache.iterdir():
            f.unlink()
        word_cache.rmdir()

    glossary_entries = conn.execute(
        "SELECT meaning_audio_path FROM glossary WHERE recording_id = ?", (recording_id,)
    ).fetchall()
    for g in glossary_entries:
        if g["meaning_audio_path"]:
            p = Path(g["meaning_audio_path"])
            if p.exists() and GLOSSARY_DIR in p.parents:
                p.unlink()
    conn.execute("DELETE FROM glossary WHERE recording_id = ?", (recording_id,))

    conn.execute("DELETE FROM word WHERE recording_id = ?", (recording_id,))

    # The recording row (which references consent_id) must go before the
    # consent row it points to, or the foreign key constraint rejects the
    # consent delete.
    consent_id = recording["consent_id"]
    conn.execute("DELETE FROM recording WHERE id = ?", (recording_id,))

    if consent_id is not None:
        consent = conn.execute(
            "SELECT audio_path FROM consent WHERE id = ?", (consent_id,)
        ).fetchone()
        if consent and consent["audio_path"]:
            p = Path(consent["audio_path"])
            if p.exists() and CONSENT_DIR in p.parents:
                p.unlink()
        conn.execute("DELETE FROM consent WHERE id = ?", (consent_id,))

    conn.execute(
        "INSERT INTO deletion_log (kind, ref_id, at) VALUES ('recording', ?, ?)",
        (recording["slug"], datetime.now(timezone.utc).isoformat()),
    )
    conn.commit()
    conn.close()
    return {"deleted": True}


@app.get("/api/recordings/{recording_id}/export.zip")
def export_recording_zip(recording_id: int):
    conn = db.get_connection()
    r = conn.execute("SELECT * FROM recording WHERE id = ?", (recording_id,)).fetchone()
    if not r:
        conn.close()
        raise HTTPException(status_code=404, detail="Recording not found")
    words = conn.execute(
        "SELECT idx, start_ms, end_ms, text_draft, text_corrected FROM word "
        "WHERE recording_id = ? ORDER BY idx",
        (recording_id,),
    ).fetchall()
    conn.close()

    words_json = json.dumps(
        {"recording_id": r["id"], "title": r["title"], "words": [dict(w) for w in words]},
        ensure_ascii=False,
        indent=2,
    )

    audio_path = Path(r["audio_path"])
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("words.json", words_json)
        if audio_path.exists():
            zf.write(audio_path, arcname=f"audio{audio_path.suffix}")
    buf.seek(0)

    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="recording_{recording_id}.zip"'},
    )


# API routes are registered above; static mounts below are catch-alls and
# must come last, or they would shadow the /api/* routes entirely.
app.mount("/media/seed", StaticFiles(directory=SEED_ROOT), name="media-seed")
app.mount("/media/attempts", StaticFiles(directory=ATTEMPTS_DIR), name="media-attempts")
app.mount("/media/consent", StaticFiles(directory=CONSENT_DIR), name="media-consent")
app.mount("/media/glossary", StaticFiles(directory=GLOSSARY_DIR), name="media-glossary")
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
