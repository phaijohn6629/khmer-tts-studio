# Automated Khmer Video Assembly Rules (Khmer TTS Studio Bridge)

## 1. API & Local Sync Configuration
- **Base URL:** `http://127.0.0.1:8000`
- **API Key:** `$KHMER_TTS_API_KEY` (format `ktts_live_…`; never commit a real key)
- **Local Export Directory:** `~/Movies/KhmerTTS_Exports/`

## 2. Automated Voiceover & Timeline Assembly Workflow
When creating or updating a Khmer lesson/story video in OpenShot (`.osp`) or OpenFilm:
1. **Format Script:** Preserve math formulas inside `$...$` or `$$...$$`, add `[pause: 0.8s]` for natural breathing gaps, and use `[Speaker]:` tags for multi-speaker dialogues.
2. **Generate Render Pack:**
   - Call `POST http://127.0.0.1:8000/api/v1/render-pack` with `Authorization: Bearer $KHMER_TTS_API_KEY` (include `"sync_to_local": true` and optional `"speaker_voices": {...}`).
   - Extract the `.zip` archive (or read directly from the synced folder returned in header `X-Saved-To`) to get `chunks/01.mp3`, `chunks/02.mp3`..., `full_voiceover.mp3`, `subtitles.srt`, and `manifest.json`.
   - `sync_to_local` only works on the desktop with `ADMIN_MODE`; otherwise download and extract the zip yourself.
3. **Sync Timeline (`manifest.json`):**
   - Read exact `file_duration_ms` for each chunk from `manifest.json`. (`start_ms`/`end_ms` are positions inside `full_voiceover.mp3` and `subtitles.srt`, not for placing the individual chunk files.)
   - Place every MP3 chunk sequentially onto the OpenShot / OpenFilm narration track with zero overlap and zero drift, match visual slides/overlays to each chunk's duration, and attach `subtitles.srt`.
   - For OpenShot, automate this with the script below.
4. **Verify:** Confirm all audio clip file paths exist and total timeline length matches `manifest.json`.

## 3. Build the OpenShot project

```bash
python3 scripts/build_openshot_timeline.py <render_pack_dir> <output.osp>
```

- Reads `manifest.json`, places `chunks/NN.mp3` back-to-back on one narration layer using exact `file_duration_ms`, and writes the `.osp`.
- Step 4 check runs on the written file: every clip file exists, clips are contiguous (no gap/overlap), and total timeline length equals the sum of `file_duration_ms` within 1 ms. Any mismatch → message on stderr and exit code 1.
- Exit codes: `0` ok, `1` verification failed, `2` bad input (missing/invalid pack).
