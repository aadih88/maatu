"""CLAUDE.md rule 13: the public repo must never contain voice audio. This
fails the build if any audio file is ever tracked by git, so a future
`git add` of a recording gets caught before it can be committed.

If this test fails on a file you believe is a legitimate, already-reviewed
exception (for example a clearly-labelled, openly-licensed, non-family demo
clip committed before this rule existed), that is a decision for a human to
make explicitly in docs/decisions.md, not something this test should
silently allow -- see docs/decisions.md (2026-11-30, privacy/AUDIO_DIR).
"""

import subprocess

AUDIO_EXTENSIONS = (".m4a", ".wav", ".mp3", ".ogg", ".aac", ".flac", ".opus", ".aiff")


def test_no_audio_file_is_tracked_by_git():
    result = subprocess.run(
        ["git", "ls-files"], capture_output=True, text=True, check=True
    )
    tracked = result.stdout.splitlines()
    audio_files = [f for f in tracked if f.lower().endswith(AUDIO_EXTENSIONS)]
    assert audio_files == [], (
        "Audio file(s) tracked by git -- the public repo must never contain "
        f"voice audio (CLAUDE.md rule 13): {audio_files}"
    )
