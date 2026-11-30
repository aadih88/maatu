# tools/

Offline scripts, run once by hand, outside the default Docker profile. Outputs get committed to `seed/` so the default profile only reads them.

- `align.py` — faster-whisper draft transcript + word timestamps. Tried for S1; transcript quality was usable but word timing had a systematic ~1s offset the model couldn't shake (tried medium/large-v3, with/without VAD). Not used for final word timing; may still be useful for draft transcript text as an F4 correction starting point.
- `trim_clip.py` — cuts a `[start_s, end_s)` segment from a longer source file using PyAV (no system ffmpeg needed). Used to pull a SPEC-sized sample out of a longer Commons recording.
- `tap_to_mark.html` — S1 fallback. Self-contained browser tool: load an audio file, paste the transcript, tap a key at each word's onset while it plays, export word-time JSON. No backend, no CDN assets.

Planned:
- `build_seed.py` — assembles `seed/` from raw clips + tap-to-mark output + consent files.
