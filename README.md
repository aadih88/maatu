# Maatu (placeholder name)

Every app teaches you Kannada. Maatu teaches you your family's — learned at a mother's table, not from a book. A learner hears a real phrase recorded by a family member, sees what it means (meaning first, script optional), hears it broken into overlapping pieces, and tries saying it back.

This is one small working prototype, tested with one family. It is not the first or only app that teaches a language this way, and no claims are made here about accuracy or learning outcomes — see **Known limits** below.

## Why

Languages and traditions live in conversations between a grandparent and a grandchild. When those conversations stop, the language fades — even if recordings and classes exist. Two kinds of products already address pieces of this, and both miss the middle:

- **The museum** (archives, oral-history projects) stores a recording. It preserves, but it doesn't teach.
- **The school** (language apps, classes) teaches from a curriculum. It teaches generic content, not your own family's voice.

Maatu is the **kitchen**: a small tool whose only job is to turn a recording an elder already made — or is willing to make — into something a learner can actually practice with, phrase by phrase, in that elder's own voice.

**The founder is user zero.** Aditya grew up speaking everyday Kannada with his parents but never learned to read or write the script — a common profile for heritage speakers: comfortable listening and speaking, weak on reading and on richer vocabulary. That's why this prototype leads with **meaning and sound, not script**: Roman spelling and the English/Hindi meaning are the primary view on every lesson page; the Kannada script is there, but secondary, by deliberate design choice (see "Know your tools" below).

**Working principles**, each one chosen to settle a specific design argument rather than left vague:
1. **Voice is the source of truth; script is a lens.** The recording is the master record — text and transliteration are just views on top of it.
2. **A person is the reference, not an algorithm.** The learner is compared with a specific elder's recording, never an abstract "correct" pronunciation.
3. **Show, never grade.** The app flags words it couldn't match; it never scores and never says "correct" or "incorrect."
4. **Consent and ownership are first-class.** Every lesson names its speaker and says a consent record exists; nothing is ever shared further than the repo's own `AUDIO_DIR`.
5. **Start from what the learner already has.** Everyday spoken phrases first; richer or traditional content later, with the same respect for consent.

## Run it

```
docker compose up
```

Opens at `http://localhost:8080`. No `.env` file is required; the default profile makes no outbound network calls and needs no API keys.

**No audio ships in this repo or image, by design** (see "Privacy: rule 13" below). On a fresh clone, every lesson's text, meaning and pronunciation data is still fully there — only the real recordings are missing, and the app says so plainly instead of showing a broken player:

| Home | Library | Lesson (no audio) |
|---|---|---|
| ![home, no audio](assets/screenshots/no_audio_home.png) | ![library, no audio](assets/screenshots/no_audio_library.png) | ![lesson, no audio](assets/screenshots/no_audio_lesson.png) |

To hear the real recordings, put them in `seed_raw/` (filenames must match `content/lessons.json`) or point `AUDIO_DIR` at wherever they live.

### Optional: GPU-accelerated scoring

The default profile falls back to a side-by-side listening compare for the "Try saying it" step (no ASR model installed, by design — see Known limits). If you have an NVIDIA GPU with `nvidia-container-toolkit` installed, you can instead run real ASR-based scoring:

```
docker compose --profile asr up -d app-asr
```

Opens at `http://localhost:8081`. This downloads a multi-gigabyte model on first run and is **not required** for the core flow to work.

## Try it with your own voice

Drop any audio file into `AUDIO_DIR` (default `seed_raw/`), then run:

```
python tools/auto_segment.py seed_raw/your_file.m4a
```

This finds the pauses in the recording (the same principle as ffmpeg's `silencedetect` — a noise floor and a minimum pause length, implemented directly over the audio samples since neither this project's dev environment nor its Docker image installs the `ffmpeg` binary) and writes the segment boundaries to `seed_raw/segments/your_file.json`. The next time you load the library, **the lesson appears on its own** — no edits to `content/lessons.json`, no restart. It shows up under "Try it yourself," with a play button and a local-only record-and-compare per part — nothing is uploaded, scored, or shared. A "Delete this test recording" button on the lesson page removes it from the library again (it can't delete the file itself, since `AUDIO_DIR` is mounted read-only — see rule 13 — so it just hides the lesson; the original file is always yours to remove directly).

Verified end-to-end: dropped a copy of an existing clip under a new name, ran the tool, confirmed it appeared as a real lesson with working audio, deleted it, confirmed it was gone.

## What's built

- **Home, Library, Lesson, Our approach** — a small static HTML/CSS/JS frontend on the existing FastAPI server, fonts bundled locally, no runtime network calls, no device-generated voices anywhere, no AI-generated "learner" photos or fake social proof. "Our approach" is clearly labelled **"Concept, not yet built"** — it describes the bigger idea (an elder records; Maatu cuts the recording and sets up the lessons; the kids learn; a steward-owned archive with the elder's consent) without claiming any of it exists beyond what's listed here.
- **Lesson flow**: **Hear** the real phrase → **See** how it makes sense (English/Hindi meaning and Roman spelling by default, script optional) → **Say it in pieces** (chain drill: overlapping word-pairs cut from the real recording, played hands-free with start/end tones) → **Try saying it** (one recorded attempt, matched/missed/not-recognised icon feedback — never a score, never "correct").
- **Starter pack** (library group): four short phrases recorded by Aditya (`namaskara`, `chaha`, `metro`, `dhanyavadagalu`; `namaskara` also has a bonus full-sentence unit), each trimmed of leading/trailing silence (`tools/trim_audio.py`), with real English/Hindi meaning audio and word-level timing found by objective silence-detection (not ASR — see `tools/word_split.py`).
- **From my mother's kitchen** (library group): two long-form "listen and repeat" lessons, no transcript, no script, no chain drill, no ASR scoring, scope `private_local`. `recipe` has 8 real "Part 1".."Part 8" segments (founder-supplied timings); `panchanga` has 12 real parts found by `tools/auto_segment.py`. Gists come only from `seed_raw/NOTES_mother.txt` if it exists — a missing or "?" gist shows nothing, never an invented one.
- **Try it yourself**: any audio file dropped into `AUDIO_DIR` and run through `tools/auto_segment.py` becomes a browsable lesson — see above.
- Every lesson shows **"Recorded by &lt;speaker&gt;. Speaker consent on file."**, with a real "Hear it" button that plays the actual consent recording.
- **Export**: every lesson page links to `/api/lessons/{id}/export.json` — its full text/metadata, never audio bytes.
- **Text-only lesson content** lives in `content/lessons.json` (Kannada text, Roman spelling, meanings, word timings, audio filenames, consent metadata) — no database for lesson content at all. Only the audio bytes are private.

## Privacy: rule 13

**The public repo and Docker image must never contain voice audio, including consent recordings.** Audio lives only in `AUDIO_DIR` (default `seed_raw/`), mounted **read-only** at run time by Docker Compose and never `COPY`'d into an image. If a recording is missing, the app shows "Recording not included in the public repo" instead of a player.

Enforced by:
- `.gitignore` / `.dockerignore`: `seed_raw/`, `local_audio/`, and every audio extension anywhere (`**/*.wav` etc. — a bare `*.wav` in `.dockerignore` only matches the build-context *root*, unlike `.gitignore`, which is a real bug this project hit and fixed).
- `tests/test_no_audio_tracked.py`: fails the build if any audio file is ever tracked by git.
- `tests/test_audio_cut.py` and `tests/test_decode_mono_pcm.py`: exercise real audio-processing logic against synthetic tones generated at test time, never a committed file.
- The git history has been rebuilt clean (verified empty via `git ls-files` / `git log --all` for every audio extension) and pushed to a fresh GitHub remote; tagged `v1-hackathon-baseline`.

Because `AUDIO_DIR` is read-only, the app never writes, moves, or deletes anything there — "deleting" a try-it-yourself lesson only hides it from the library (tracked in the app's own writable data directory), never the learner's own file.

## What's deliberately not finished

- Pitch-contour compare (SHOULD-priority, F9) is not built.
- Glossary and per-word pronunciation breakdown (from an earlier build of this prototype, keyed to a different, now-retired content model) are not part of this lesson-based rebuild.
- Extra polish on the "Try saying it" echo feedback and on the chain-drill animation / script-lens were explicitly scoped out to close the build — the underlying features work, just unpolished.

## Known limits

- **This is a prototype, tested with one family.** No evidence this method improves learning; that is a hypothesis, not a result.
- **One speaker's worth of short phrases, plus two longer clips from a second speaker.** Nothing here generalizes to other families, dialects, or recording conditions yet.
- **Speech recognition for scoring is imperfect and often unavailable.** The default profile has no ASR model installed at all (by design, see below) and falls back to side-by-side listening; even with the optional GPU profile, Kannada ASR has a known, non-trivial word-error rate on real speech.
- **Word-level timing for the four short phrases comes from silence-detection, not ASR or a human tap-to-mark pass.** `tools/word_split.py` finds gaps in the waveform and reports voiced segments between them — it does not know or guess what any word is, only where the pauses are. A real decode bug was found and fixed here (stereo audio was silently double-counted, inflating every timestamp 2x for one code path) — see `tests/test_decode_mono_pcm.py`.
- **`tools/auto_segment.py` reimplements ffmpeg's `silencedetect` logic directly over decoded samples**, since the `ffmpeg` binary isn't installed in this project's dev environment or Docker image — same specification (noise floor, minimum pause, merge/split/cap rules), not a shell-out.
- **Some optional profile dependencies have non-commercial licences** (see `LICENSES.md` — flagged there, not used in the default profile).
- **Hindi text renders without a bundled Devanagari webfont** (no network call to fetch one); it falls back to whatever Devanagari-capable font exists on the viewer's system.
- **GPU-accelerated ASR scoring is slow on very new GPUs.** On an NVIDIA RTX 50-series (Blackwell, compute capability sm_120), current stable PyTorch/CTranslate2 builds don't have optimized kernels for this architecture yet. Doesn't affect the default (no-GPU) profile.
- Accessible basics (keyboard focus, contrast) have not been audited for WCAG compliance.
- Clean-room tested (fresh clone, no `.env`, no audio, `docker compose up`) on the development machine and from a true fresh `git clone` of the GitHub remote; not yet verified on a second physical machine.

## For judges: where to look

- **The core loop**: Library → pick "At the chai shop" (3 words, the clearest demo) → Hear → See (Roman/meaning first) → **Say it in pieces** (hands-free, tone-cued, click Start) → Try saying it.
- **The honesty discipline**: every number and label in the app is either real data or explicitly says it isn't — no invented transcripts, no fake "correct," no claims of uniqueness. `README` "Known limits" below is the uncomfortable-truths list, on purpose.
- **The privacy design**: clone the repo, `docker compose up`, no `.env`, no audio anywhere — and the app still fully explains itself (see the no-audio screenshots above). That's "Privacy: rule 13," the single rule this build was most protective of.
- **The extensibility story**: "Try it with your own voice" (above) is a real, working path from "I have an audio file" to "it's a lesson," with no code changes.

## Licences

See `LICENSES.md` (repo root) for every third-party model, font, and audio source used, including licence terms and any non-commercial flags.

## Build spec

This prototype was built against a working functional spec and a product-strategy document kept alongside it during development (problem framing, personas, acceptance criteria, architecture, schedule). Those are internal working documents and aren't part of this published repo; the "Why" section above and this README carry the parts a reader outside the project needs.
