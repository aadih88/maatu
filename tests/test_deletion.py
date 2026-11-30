import json
import sqlite3

import pytest

from app import db


@pytest.fixture
def seeded_conn(tmp_path, monkeypatch):
    seed_dir = tmp_path / "seed" / "recordings" / "test_rec"
    seed_dir.mkdir(parents=True)
    (seed_dir / "meta.json").write_text(
        json.dumps(
            {
                "title": "Test",
                "family_name": "Test family",
                "speaker_name": "Test speaker",
                "audio_file": "audio.wav",
            }
        ),
        encoding="utf-8",
    )
    (seed_dir / "audio.wav").write_bytes(b"not-real-audio")
    (seed_dir / "words.json").write_text(
        json.dumps([{"idx": 0, "start_ms": 0, "end_ms": 100, "text_draft": "w"}]),
        encoding="utf-8",
    )

    monkeypatch.setattr(db, "SEED_DIR", tmp_path / "seed" / "recordings")

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    db.init_schema(conn)
    db.load_seed_data(conn)
    yield conn
    conn.close()


def test_recording_is_seeded(seeded_conn):
    row = seeded_conn.execute("SELECT slug FROM recording").fetchone()
    assert row["slug"] == "test_rec"


def test_deleted_recording_is_not_resurrected_on_reseed(seeded_conn):
    conn = seeded_conn
    conn.execute("DELETE FROM word WHERE recording_id = (SELECT id FROM recording WHERE slug='test_rec')")
    conn.execute("DELETE FROM recording WHERE slug = 'test_rec'")
    conn.execute(
        "INSERT INTO deletion_log (kind, ref_id, at) VALUES ('recording', 'test_rec', '2026-11-29T00:00:00')"
    )
    conn.commit()

    # Simulate a restart: load_seed_data runs again against the same seed/ dir.
    db.load_seed_data(conn)

    row = conn.execute("SELECT * FROM recording WHERE slug = 'test_rec'").fetchone()
    assert row is None, "a deleted recording must not reappear after reseeding"


def test_undeleted_recording_survives_reseed(seeded_conn):
    conn = seeded_conn
    # No deletion_log entry -- a second load_seed_data call (another restart)
    # must not duplicate or disturb the existing row.
    db.load_seed_data(conn)
    rows = conn.execute("SELECT * FROM recording WHERE slug = 'test_rec'").fetchall()
    assert len(rows) == 1
