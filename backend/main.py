import asyncio
import base64
import json
import re
import shutil
import uuid
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from audio_post import ffmpeg_available
from quota import check_quota, log_usage
from rate_limit import check_script_rate_limit
from providers.voxcpm import _api_url, resolve_remote_url, validate_remote_url
from script_director import prepare_script
from text_processor import normalize_keeping_pause_tags
from tts_engine import (
    DEFAULT_PITCH,
    DEFAULT_RATE,
    build_srt,
    merge_chunks,
    merged_mp3,
    synthesize_khmer_speech,
)

app = FastAPI(title="Khmer TTS Studio API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOADED_VOICES_DIR = Path(__file__).resolve().parent / "uploaded_voices"
UPLOADED_VOICES_DIR.mkdir(parents=True, exist_ok=True)
MAX_VOICE_UPLOAD_BYTES = 15 * 1024 * 1024  # 15 MB
MAX_MERGE_CHUNKS = 300
MAX_MERGE_BYTES = 80 * 1024 * 1024  # 80 MB
MAX_REFERENCE_B64_CHARS = 2_000_000  # WAV ~1.5MB (Frontend ផ្ញើ ≤15 វិនាទី 24kHz mono ≈ 720KB)


class PronunciationRule(BaseModel):
    find: str = Field(..., min_length=1, max_length=60)
    replace: str = Field(..., min_length=1, max_length=120)


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=5000)
    voice: str = Field(default="female", pattern="^(male|female)$")
    rate: str = Field(default=DEFAULT_RATE)
    pitch: str = Field(default=DEFAULT_PITCH)
    engine: str = Field(default="standard", pattern="^(standard|google|gemini|voxcpm)$")
    studio: bool = Field(default=True)
    uid: str = Field(default="guest")
    clone_voice_id: Optional[str] = Field(default=None)
    # សំឡេងគំរូពី Voice Profile ក្នុង Browser (WAV ជា base64) — ប្រើតែជាមួយ VoxCPM2
    prompt_wav_b64: Optional[str] = Field(default=None, max_length=MAX_REFERENCE_B64_CHARS)
    prompt_text: Optional[str] = Field(default=None, max_length=500)
    cfg_value: float = Field(default=2.0, ge=1.0, le=3.0)
    voice_style: Optional[str] = Field(default=None, pattern="^narrator$")
    colab_url: Optional[str] = Field(default=None, max_length=200)
    style_prompt: Optional[str] = Field(default=None, max_length=200)  # ប្រើតែជាមួយ Gemini
    custom_rules: List[PronunciationRule] = Field(default_factory=list, max_length=100)


class NormalizeRequest(BaseModel):
    text: str = Field(..., max_length=5000)
    engine: str = Field(default="standard", pattern="^(standard|google|gemini|voxcpm)$")
    custom_rules: List[PronunciationRule] = Field(default_factory=list, max_length=100)


class ScriptPrepareRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=20000)
    persona: str = Field(default="teacher", pattern="^(teacher|storyteller|news|custom)$")
    custom_instruction: str = Field(default="", max_length=500)
    max_chars: int = Field(default=200, ge=50, le=1000)
    mode: str = Field(default="ai", pattern="^(ai|fast)$")


FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


@app.get("/")
def health_check(request: Request):
    """Browser → បើកកម្មវិធី (ពេលដំណើរការលើម៉ាស៊ីនផ្ទាល់) | ឧបករណ៍ផ្សេង (Render) → JSON health"""
    index = FRONTEND_DIR / "index.html"
    if "text/html" in request.headers.get("accept", "") and index.exists():
        return FileResponse(index)
    return {"status": "ok", "service": "Khmer TTS Studio"}


@app.post("/api/normalize")
def normalize_preview(req: NormalizeRequest):
    """មើលជាមុនថា លេខ និងសមីការនឹងត្រូវអានជាខ្មែរដូចម្តេច (មិនប្រើ TTS)"""
    rules = [(r.find, r.replace) for r in req.custom_rules]
    try:
        return {"normalized": normalize_keeping_pause_tags(req.text, req.engine, rules)}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/script/prepare")
def prepare_batch_script(req: ScriptPrepareRequest, request: Request):
    """Batch / Lesson Mode៖ រៀបចំស្គ្រីបវែងជាកំណាត់ៗ (Gemini ឬ fallback) — mode="fast" មិនប្រើ Gemini"""
    if req.mode != "fast":  # កាត់រហ័សមិនប្រើកូតា API ទេ
        check_script_rate_limit(request)
    result = prepare_script(req.text, req.persona, req.custom_instruction, req.max_chars, req.mode)
    if not result["chunks"]:
        raise HTTPException(status_code=400, detail="អត្ថបទមិនអាចទទេបានទេ។")
    return result


@app.post("/api/audio/merge")
async def merge_audio(
    files: List[UploadFile] = File(...),
    texts: str = Form(...),  # JSON list ត្រូវនឹងលំដាប់ files
    output: str = Form("mp3", pattern="^(mp3|srt)$"),
):
    """Batch Mode៖ បញ្ចូលសំឡេងកំណាត់ទាំងអស់ជា MP3 តែមួយ ឬបង្កើតចំណងជើងរង .srt ដែលត្រូវពេលគ្នា"""
    try:
        captions = json.loads(texts)
        valid = isinstance(captions, list) and all(isinstance(t, str) for t in captions)
    except ValueError:
        valid = False
    if not valid or len(captions) != len(files):
        raise HTTPException(status_code=400, detail="ចំនួនអត្ថបទមិនត្រូវនឹងចំនួនសំឡេង។")
    if len(files) > MAX_MERGE_CHUNKS:
        raise HTTPException(status_code=400, detail=f"កំណាត់ច្រើនពេក (អតិបរមា {MAX_MERGE_CHUNKS})។")
    if not ffmpeg_available():
        raise HTTPException(status_code=500, detail="រកមិនឃើញ FFmpeg នៅលើម៉ាស៊ីន Server ទេ។")

    clips, total = [], 0
    for upload in files:
        data = await upload.read()
        total += len(data)
        if not data:
            raise HTTPException(status_code=400, detail="ឯកសារសំឡេងទទេ មិនអាចប្រើបានទេ។")
        if total > MAX_MERGE_BYTES:
            raise HTTPException(status_code=400, detail="សំឡេងសរុបធំពេក (អតិបរមា 80MB)។")
        clips.append(data)

    try:
        if output == "srt":
            _, timings = await merge_chunks(clips, captions)
            return Response(content=build_srt(captions, timings), media_type="application/x-subrip")
        return Response(content=await merged_mp3(clips, captions), media_type="audio/mpeg")
    except RuntimeError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/status")
async def server_status(colab_url: Optional[str] = None):
    """ពិនិត្យស្ថានភាព Colab GPU (បើមាន URL) — បើមិនដំណើរការ ប្រើ Backup API"""
    # URL ដៃពី Frontend ត្រូវផ្ទៀងផ្ទាត់ → បើគ្មាន ប្រើ Auto-Sync (COLAB_AUTO_SYNC_URL) → VOXCPM_API_URL ក្នុង .env
    url = await resolve_remote_url(colab_url) if colab_url else (
        (await resolve_remote_url(None)) or _api_url() or None
    )
    colab = None
    if colab_url or url:
        colab = False
        if url:
            import urllib.request

            def ping() -> bool:
                try:
                    with urllib.request.urlopen(f"{url.rstrip('/')}/health", timeout=6) as r:
                        return r.status == 200
                except Exception:
                    return False

            colab = await asyncio.to_thread(ping)
    return {"colab": colab, "backup": True}


@app.get("/api/quota/{uid}")
def get_quota(uid: str):
    """ពិនិត្យកូតាដែលនៅសល់សម្រាប់បង្ហាញលើ Frontend"""
    _, quota_info = check_quota(uid, "gemini", 0)
    return quota_info


@app.get("/api/voices")
def list_cloned_voices(uid: str = "guest"):
    """បង្ហាញបញ្ជីសំឡេងគំរូដែលបានរក្សាទុក"""
    voices = []
    for meta_file in sorted(
        UPLOADED_VOICES_DIR.glob("vc_*.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    ):
        try:
            data = json.loads(meta_file.read_text(encoding="utf-8"))
            wav_file = UPLOADED_VOICES_DIR / f"{data['voice_id']}.wav"
            if wav_file.exists() and data.get("uid", "guest") in (uid, "guest"):
                voices.append(
                    {
                        "voice_id": data["voice_id"],
                        "name": data.get("name", "សំឡេងគំរូ"),
                        "prompt_text": data.get("prompt_text", ""),
                    }
                )
        except Exception:
            continue
    return {"voices": voices}


@app.post("/api/voices/upload")
async def upload_clone_voice(
    file: UploadFile = File(...),
    name: str = Form("សំឡេងគំរូរបស់ខ្ញុំ"),
    prompt_text: str = Form(""),
    uid: str = Form("guest"),
):
    """ផ្ទុកឡើង និងបម្លែងសំឡេងគំរូ (.m4a, .mp3, .wav) ទៅជា 48kHz WAV សម្រាប់ VoxCPM2"""
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="ឯកសារសំឡេងទទេ មិនអាចប្រើបានទេ។")
    if len(raw_bytes) > MAX_VOICE_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="ឯកសារសំឡេងធំពេក (អតិបរមា 15MB)។")

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise HTTPException(status_code=500, detail="រកមិនឃើញ FFmpeg នៅលើម៉ាស៊ីន Server ទេ។")

    voice_id = f"vc_{uuid.uuid4().hex[:10]}"
    out_wav = UPLOADED_VOICES_DIR / f"{voice_id}.wav"
    out_meta = UPLOADED_VOICES_DIR / f"{voice_id}.json"

    # បម្លែងជា 48kHz mono PCM WAV និងកាត់ត្រឹម 20 វិនាទីដំបូងដោយស្វ័យប្រវត្តិ
    proc = await asyncio.create_subprocess_exec(
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
        "-i", "pipe:0",
        "-t", "20", "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le",
        str(out_wav),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await asyncio.wait_for(proc.communicate(raw_bytes), timeout=30)
    if proc.returncode != 0 or not out_wav.exists():
        err_msg = stderr.decode("utf-8", errors="ignore")[:150]
        raise HTTPException(
            status_code=400,
            detail=f"មិនអាចអានឯកសារសំឡេងនេះបានទេ (សូមប្រើ .wav, .mp3 ឬ .m4a)៖ {err_msg}",
        )

    clean_name = (name or "").strip()[:60] or "សំឡេងគំរូរបស់ខ្ញុំ"
    clean_prompt = (prompt_text or "").strip()[:500]
    meta = {
        "voice_id": voice_id,
        "name": clean_name,
        "prompt_text": clean_prompt,
        "uid": uid or "guest",
    }
    out_meta.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    return {"voice_id": voice_id, "name": clean_name, "prompt_text": clean_prompt}


@app.delete("/api/voices/{voice_id}")
def delete_cloned_voice(voice_id: str):
    if not re.match(r"^vc_[a-f0-9]{10}$", voice_id):
        raise HTTPException(status_code=400, detail="លេខសម្គាល់សំឡេងមិនត្រឹមត្រូវ។")
    wav_file = UPLOADED_VOICES_DIR / f"{voice_id}.wav"
    meta_file = UPLOADED_VOICES_DIR / f"{voice_id}.json"
    if wav_file.exists():
        wav_file.unlink()
    if meta_file.exists():
        meta_file.unlink()
    return {"deleted": voice_id}


def decode_reference_wav(data: Optional[str]) -> Optional[bytes]:
    """ឌិកូដសំឡេងគំរូ base64 ហើយពិនិត្យថាជា WAV ពិតប្រាកដ។"""
    if not data:
        return None
    try:
        wav = base64.b64decode(data, validate=True)
    except ValueError:
        wav = b""
    if wav[:4] != b"RIFF" or wav[8:12] != b"WAVE":
        raise HTTPException(status_code=400, detail="សំឡេងគំរូត្រូវតែជាឯកសារ WAV ត្រឹមត្រូវ។")
    return wav


@app.post("/api/tts")
async def generate_tts(req: TTSRequest):
    char_count = len(req.text)
    prompt_wav = decode_reference_wav(req.prompt_wav_b64) if req.engine == "voxcpm" else None

    allowed, quota_info = check_quota(req.uid, req.engine, char_count)
    if not allowed:
        raise HTTPException(status_code=429, detail=quota_info)

    try:
        audio_bytes = await synthesize_khmer_speech(
            text=req.text,
            voice_key=req.voice,
            rate=req.rate,
            pitch=req.pitch,
            studio=req.studio,
            engine=req.engine,
            clone_voice_id=req.clone_voice_id,
            cfg_value=req.cfg_value,
            voice_style=req.voice_style,
            remote_url=await resolve_remote_url(req.colab_url),
            style_prompt=req.style_prompt,
            custom_rules=[(r.find, r.replace) for r in req.custom_rules],
            prompt_wav=prompt_wav,
            prompt_text=req.prompt_text,
        )

        log_usage(req.uid, req.engine, char_count)

        return Response(
            content=audio_bytes,
            media_type="audio/mpeg",
            headers={"Content-Disposition": 'inline; filename="khmer_tts.mp3"'},
        )
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"បំប្លែងសំឡេងបរាជ័យ៖ {str(e)}")


# ផ្តល់ឯកសារ Frontend (app.js, style.css) — ដាក់ចុងក្រោយ ដើម្បីកុំបាំង /api/*
if FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND_DIR), name="frontend")
