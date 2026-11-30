# AGENTS.md: operating rules for coding agents (Codex, Claude Code)

This repo builds "Maatu" (placeholder name), a voice-first heritage-language learning prototype for a hackathon. Read, in order: `docs/SPEC.md`, then `docs/PRODUCT_STRATEGY.md`.

`docs/` and `design/` are gitignored (2026-11-30, founder's call): internal planning docs, decision log, test log, and the v0 design source stay on the local working machine, not in the public repo. Keep maintaining them exactly as before (rules 9/10 below still apply) -- this only changes what gets published, not how the project is run. `LICENSES.md` (repo root) is the one exception and must stay published and current.

## Rules
1. **Do not invent data.** No made-up transcripts, timings, statistics or user quotes. If something is simulated, label it "simulated" in code and UI.
2. **No secrets.** Never commit keys, tokens or `.env`. Only `.env.example` with placeholders. A feature that needs a key shows "key not set".
3. **Default profile is offline.** `docker compose up` with no `.env` must start and show the main screen with zero outbound network calls. Heavy or gated models go in optional Compose profiles.
4. **Never grade.** The UI shows matched, missed or not recognised words. It never says a pronunciation is correct or incorrect and never gives a score for sacred or traditional content.
5. **Elder's audio only.** Drills are cut from the original recording. No synthetic voices.
6. **Consent first.** No recording is playable in public mode without a consent record. Deletion and export must work.
7. **Respect licences.** Record every model and dataset licence in `LICENSES.md` (repo root -- the only `docs/`-adjacent file that's published; `docs/` itself is gitignored, internal working notes). Flag non-commercial licences (for example CC-BY-NC weights).
8. **Hackathon code only.** Code must be written during the hackathon; attribute third-party code and models.
9. **Run tests before each commit; make small commits** with clear messages.
10. **When ambiguous, ask** or record the decision in `docs/decisions.md`; do not guess silently.
11. **Fallbacks:** if a spike in SPEC section 5 fails, take the listed fallback and log it.
12. **Do not claim** outcomes, accuracy or "first of its kind" in README or UI text. Put limits in the README.
13. **The public repo and Docker image must never contain voice audio, including consent recordings.** Audio lives only in `AUDIO_DIR` (default `seed_raw/`), mounted read-only at run time. If a recording is missing, show "Recording not included in the public repo" instead of a player.

## Priorities
MUST features first (F1 to F7), SHOULD (F8, F9) only after a clean-room test passes, COULD last. Never cut F1, F3, F6, F7.

## Working with two agents
Use one primary builder. A second agent may review (read-only) or work on a separate branch or worktree on separate files (docs, tests). Do not edit the same files concurrently.

## Commands
Fill in as the repo is built: `docker compose up`, `pytest`, lint command.
