# CLAUDE.md — Khmer TTS Studio

Khmer text-to-speech web app aimed at math teaching. See `BLUEPRINT.md` for the phase roadmap (Phases 1–3 done; Phase 4: Azure Speech + Firebase).

## 1. Architecture

| Part | Stack | Host |
|---|---|---|
| `backend/` | Python, FastAPI, edge-tts | Render |
| `frontend/` | Vanilla HTML/CSS/JS | GitHub Pages |

- `main.py` — API: `GET /` (health), `POST /api/tts` (`text` ≤ 5000 chars, `voice` male|female, `rate`, `pitch`). Returns MP3.
- `tts_engine.py` — single entry point (`synthesize_khmer_speech`): normalize → pause segments → provider → optional Studio Warmth. It never calls a TTS service directly.
- `providers/` — the **only** place that touches TTS services. `base.py` (interface), `standard.py` (edge-tts; voices `km-KH-PisethNeural` male, `km-KH-SreymomNeural` female), `google.py` (Google Cloud TTS, needs `GOOGLE_TTS_API_KEY`). Register new providers in `providers/__init__.py`.
- `audio_post.py` — optional FFmpeg "Studio Warmth" (no-op when ffmpeg is missing).
- VoxCPM2 remote server (Colab/Modal) contract: `POST /synthesize` with `text`, `voice`, `style_prompt`, optional `prompt_wav_b64` + `prompt_text`, and `cfg_value` (1.0–3.0, Stability from the UI). The server must pass `cfg_value=req.cfg_value` to `model.generate()` — never hardcode it (see `modal_voxcpm_server.py`).
- Remote URL priority: UI `colab_url` (must be https on an allowed tunnel domain, see `ALLOWED_TUNNEL_SUFFIXES` in `providers/voxcpm.py`) → `COLAB_AUTO_SYNC_URL` (https link to a Gist/Drive file holding the active tunnel URL; its content is re-validated, cached 30 s) → `VOXCPM_API_URL`. `/api/status` follows the same order.
- `Start_Khmer_TTS.command` starts the API on :8000, which also serves `frontend/` at `/` for browsers.
- API keys live in `backend/.env` (git-ignored; copy from `.env.example`). Never in `frontend/`.
- `text_processor.py` — `normalize_math_and_numbers()`, `clean_khmer_text()`, `split_text_chunks()` (800 chars).
- `khmer_math_lexicon.py` — vocabulary data only (symbols, functions, units, abbreviations, A–Z sounds, classroom phrases, prosody connectors).
- `khmer_normalizer.py` — `auto_normalize()` (`POST /api/normalize/auto`): rewrites standalone numbers, `$14.50`, `75%`, dates, units as Khmer words; never touches `$...$`/`$$...$$`, `[pause: Xs]` or speaker tags. Its vocabulary lives in the lexicon (`NORMALIZER_UNITS`, `KHMER_MONTHS`).
- Dialogue: `[គ្រូ]: …` tags (`SPEAKER_TAG` in `text_processor.py`) are parsed by `script_director.parse_dialogue`; `/api/script/prepare` then returns `mode: "dialogue"` with parallel `speakers`. The frontend maps each speaker to a voice/style (localStorage) and applies it per chunk in `generateChunk`.
- Mastering (`audio_post.py`, via static-ffmpeg): optional per-chunk trim + two-pass `loudnorm` −14 LUFS (`trim_silence` / `normalize_loudness` on `/api/tts`, applied after the cache), and BGM (MP3/WAV ≤ 15 MB, volume %, 2 s fade-out) mixed only into the merged MP3 / `full_voiceover.mp3`, never into `chunks/NN.mp3`.
- Pipeline: `main.py` → `tts_engine.py` → normalize → pause segments → chunk → edge-tts → join with silence.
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

Pause lengths live in `text_processor.py`: paragraph 600 ms, `។ ? !` or newline 400 ms, `៖` 250 ms. `normalize_math_and_numbers()` must keep newlines (use `[^\S\n]` rather than `\s` in regexes that consume whitespace). `tts_engine.py` trims edge-tts's own clip padding using word timings and fills with silent MP3 frames (24 kHz, 48 kbps mono).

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

## 6. Video Assembly

Automated OpenFilm voiceover workflow (render-pack → `film.html` narration track + verification): see [`VIDEO_ASSEMBLY.md`](VIDEO_ASSEMBLY.md). Script: `scripts/build_openfilm_timeline.py`; tests: `backend/test_build_openfilm_timeline.py`.
