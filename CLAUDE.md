# CLAUDE.md — Khmer TTS Studio

Khmer text-to-speech web app aimed at math teaching. See `BLUEPRINT.md` for the phase roadmap (Phases 1–3 done; Phase 4: Azure Speech + Firebase).

## 1. Architecture

| Part | Stack | Host |
|---|---|---|
| `backend/` | Python, FastAPI, edge-tts | Render |
| `frontend/` | Vanilla HTML/CSS/JS | GitHub Pages |

- `main.py` — API: `GET /` (health), `POST /api/tts` (`text` ≤ 5000 chars, `voice` male|female, `rate`, `pitch`). Returns MP3.
- `tts_engine.py` — the **only** file that touches the TTS engine. Voices: `km-KH-PisethNeural` (male), `km-KH-SreymomNeural` (female).
- `text_processor.py` — `normalize_math_and_numbers()`, `clean_khmer_text()`, `split_text_chunks()` (800 chars).
- `khmer_math_lexicon.py` — vocabulary data only (symbols, functions, units, abbreviations, A–Z sounds, classroom phrases, prosody connectors).
- Pipeline: `main.py` → `tts_engine.py` → normalize → chunk → edge-tts.
- `frontend/app.js` calls the Render URL in `API_URL`. Render may take ~30–50 s to wake from sleep.

## 2. Coding Standards

- Keep it lightweight and modular. No React or other heavy frameworks, no build step; add dependencies only when necessary.
- **Preserve existing working features** (sample/clear buttons, wake-up notice, saved settings, playback, MP3 download).
- Audio stays in memory as `bytes`; no MP3 files written on the server (local tests excepted).
- No API keys in `frontend/`. Enforce input limits in the backend.
- Write user-facing messages and code comments in Khmer, matching existing files.

## 3. Khmer Math & Teaching Rules

- All math expressions and symbols **must** go through `khmer_math_lexicon.py` (MoEYS standard, grades 7–12) before synthesis. Never send raw text to edge-tts.
- Add new terms to the lexicon, not as inline strings in the engine. Parsing and regex logic belongs in `text_processor.py`.
- Order matters, both in `normalize_math_and_numbers()` and within lexicon lists: longer or more specific tokens come first (`≠` before `=`, `km^2` before `km`, `+∞` before `∞`).
- Add Latin tokens that must not be spelled letter by letter to `RESERVED_WORDS`.

## 4. Prosody & Pacing Rules

- Pace like a natural teacher, with **real silence pauses** at Khmer sentence boundaries: `។`, `៖`, `?`, `!`, and newlines.
- `!` directly after a digit or Latin letter means factorial, not a sentence end.
- `។ល។` is an abbreviation, not two boundaries.
- Keep classroom phrasing natural (`CLASSROOM_EXPRESSIONS`, `PROSODY_CONNECTORS`).

**Current gap:** real silence is not implemented yet. Pauses rely on punctuation and inserted commas, and `normalize_math_and_numbers()` collapses newlines into spaces, so newline boundaries are lost.

## 5. Verification Rule

Complete **one task at a time** and test locally before committing.

```bash
cd backend
source .venv/bin/activate
pip install -r requirements.txt

# Text normalization (offline)
python -c 'from text_processor import normalize_math_and_numbers as n; print(n("x^2 + 3 = 7។"))'

# Synthesis (needs internet; writes to test_outputs/) — listen to the results
python test_phase1.py

# API
uvicorn main:app --reload --port 8000
```

- Frontend: `python3 -m http.server 5500 -d frontend` from the project root. To test against the local backend, point `API_URL` in `app.js` to `http://127.0.0.1:8000/api/tts`, and restore the Render URL before committing.
- For lexicon or regex changes, check the normalized text for the new case and for existing math, decimals, units, and grade ranges.

## Known Issues

- `app.js` saves and restores settings using IDs `rateInput`/`rateSlider` and `pitchInput`/`pitchSlider`, but the HTML uses `rateRange`/`pitchRange`, so only the voice choice persists.
- `MATH_SYMBOLS` in `text_processor.py` is unused; the lexicon's `MOEYS_MATH_SYMBOLS` is the live list.
