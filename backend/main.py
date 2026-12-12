import asyncio
import base64
import json
import os
import re
import shutil
import uuid
from pathlib import Path
from urllib.parse import quote
from typing import Dict, List, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.security import HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
import api_keys
import costs
from api_keys import Identity
from audio_post import BGM_DEFAULT_VOLUME_PCT, ffmpeg_available, is_supported_bgm
from khmer_normalizer import auto_normalize
from local_export import DEFAULT_EXPORT_DIR, local_export_available, save_pack_locally
from quota import check_quota, log_usage
from rate_limit import check_script_rate_limit
from providers.voxcpm import _api_url, resolve_remote_url, validate_remote_url
from script_director import MAX_SPEAKERS, parse_dialogue, prepare_script, strip_speaker_tags
from text_processor import normalize_keeping_pause_tags
from tts_engine import (
    DEFAULT_PITCH,
    DEFAULT_RATE,
    TTSUpstreamError,
    build_render_pack,
    build_srt,
    is_cached,
    master_text_clip,
    merge_chunks,
    merged_mp3,
    synthesize_cached,
)

PUBLIC_API_URL = os.getenv("PUBLIC_API_URL", "https://khmer-tts-studio.onrender.com")

app = FastAPI(
    title="Khmer TTS Studio API",
    version="1.6.0",
    description=(
        "Khmer text-to-speech for math teaching. Authenticate with `Authorization: Bearer ktts_live_...` "
        "(create a key in the web app: Settings → AI Agent & Developer API). "
        "Typical agent flow: `POST /api/v1/render-pack` with a `script` (or `chunks`) → download a .zip "
        "containing `chunks/NN.mp3`, `full_voiceover.mp3`, `subtitles.srt` and `manifest.json` "
        "(exact per-chunk millisecond durations) for OpenFilm timelines. "
        "Usage is limited by rolling 5-hour and weekly character quotas; check `GET /api/v1/usage`."
    ),
    servers=[{"url": PUBLIC_API_URL}],
)

bearer_scheme = HTTPBearer(
    auto_error=False, scheme_name="ApiKeyBearer", bearerFormat="ktts_live_...",
    description="Developer / AI-agent API key, e.g. `ktts_live_...`. Create one in Settings → AI Agent & Developer API.",
)


def current_identity(request: Request, _credentials=Depends(bearer_scheme)) -> Identity:
    """អត្តសញ្ញាណពី Authorization (API Key ឬ Firebase ID token) — បើគ្មាន = អនាមិក"""
    return api_keys.get_identity(request)


def admin_identity(identity: Identity = Depends(current_identity)) -> Identity:
    if not identity.is_admin:
        raise HTTPException(status_code=403, detail="សម្រាប់ Admin ប៉ុណ្ណោះ។")
    return identity


def key_manager_identity(request: Request, _credentials=Depends(bearer_scheme)) -> Identity:
    return api_keys.require_key_manager(request)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Saved-To", "X-Cache"],
)

UPLOADED_VOICES_DIR = Path(__file__).resolve().parent / "uploaded_voices"
UPLOADED_VOICES_DIR.mkdir(parents=True, exist_ok=True)
MAX_VOICE_UPLOAD_BYTES = 15 * 1024 * 1024  # 15 MB
MAX_MERGE_CHUNKS = 300
MAX_MERGE_BYTES = 80 * 1024 * 1024  # 80 MB
MAX_BGM_BYTES = 15 * 1024 * 1024  # 15 MB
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
    # Studio Mastering (ស្រេចចិត្ត) — ធ្វើក្រោយ cache ដូច្នេះមិនប៉ះសំឡេងដើម
    trim_silence: bool = Field(default=False, description="Trim excess leading/trailing silence.")
    normalize_loudness: bool = Field(default=False, description="Normalize to -14 LUFS.")
    fresh: bool = Field(default=False, description="Re-take: skip the audio cache and synthesize again (replaces the cached clip).")


class NormalizeRequest(BaseModel):
    text: str = Field(..., max_length=5000)
    engine: str = Field(default="standard", pattern="^(standard|google|gemini|voxcpm)$")
    custom_rules: List[PronunciationRule] = Field(default_factory=list, max_length=100)


class AutoNormalizeRequest(BaseModel):
    text: str = Field(..., max_length=20000)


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


@app.post("/api/normalize/auto")
def auto_normalize_text(req: AutoNormalizeRequest):
    """Auto-Normalize៖ លេខ រូបិយប័ណ្ណ ភាគរយ កាលបរិច្ឆេទ ឯកតា → ពាក្យខ្មែរ (រក្សា $...$ និង [pause: Xs])។ មិនប្រើ TTS/កូតា"""
    normalized = auto_normalize(req.text)
    return {"normalized": normalized, "changed": normalized != req.text.replace("\r\n", "\n").strip()}


@app.post("/api/script/prepare")
def prepare_batch_script(req: ScriptPrepareRequest, request: Request):
    """Batch / Lesson Mode៖ រៀបចំស្គ្រីបវែងជាកំណាត់ៗ (Gemini ឬ fallback) — mode="fast" មិនប្រើ Gemini"""
    if req.mode != "fast":  # កាត់រហ័សមិនប្រើកូតា API ទេ
        check_script_rate_limit(request)
    result = prepare_script(req.text, req.persona, req.custom_instruction, req.max_chars, req.mode)
    if not result["chunks"]:
        raise HTTPException(status_code=400, detail="អត្ថបទមិនអាចទទេបានទេ។")
    return result


async def read_bgm(upload: Optional[UploadFile]) -> Optional[bytes]:
    """អាន និងផ្ទៀងផ្ទាត់តន្ត្រីផ្ទៃខាងក្រោយ (MP3/WAV ≤ 15MB) — គ្មានឯកសារ → None"""
    if upload is None:
        return None
    data = await upload.read(MAX_BGM_BYTES + 1)
    if not data:
        return None
    if len(data) > MAX_BGM_BYTES:
        raise HTTPException(status_code=400, detail="ឯកសារតន្ត្រីធំពេក (អតិបរមា 15MB)។")
    if not is_supported_bgm(data):
        raise HTTPException(status_code=400, detail="តន្ត្រីផ្ទៃខាងក្រោយត្រូវតែជា MP3 ឬ WAV។")
    return data


@app.post("/api/audio/merge")
async def merge_audio(
    files: List[UploadFile] = File(...),
    texts: str = Form(...),  # JSON list ត្រូវនឹងលំដាប់ files
    output: str = Form("mp3", pattern="^(mp3|srt)$"),
    bgm: Optional[UploadFile] = File(None, description="Optional background music (MP3/WAV)."),
    bgm_volume: float = Form(BGM_DEFAULT_VOLUME_PCT, ge=0, le=100, description="BGM volume, percent."),
    normalize_loudness: bool = Form(False, description="Normalize the merged MP3 to -14 LUFS."),
):
    """Batch Mode៖ បញ្ចូលសំឡេងកំណាត់ទាំងអស់ជា MP3 តែមួយ ឬបង្កើតចំណងជើងរង .srt ដែលត្រូវពេលគ្នា
    ស្រេចចិត្ត៖ តន្ត្រីផ្ទៃខាងក្រោយ (រសាត់ ២ វិនាទីចុង) និង -14 LUFS"""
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
    bgm_data = await read_bgm(bgm)

    try:
        if output == "srt":
            _, timings = await merge_chunks(clips, captions)
            return Response(content=build_srt(captions, timings), media_type="application/x-subrip")
        return Response(
            content=await merged_mp3(clips, captions, bgm_data, bgm_volume, normalize_loudness),
            media_type="audio/mpeg",
        )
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


# ===== ការគិតកូតា + ពិដានចំណាយ + Cache (ប្រើរួមដោយ /api/tts, /batch, /render-pack) =====
CAP_MESSAGE = "សេវាសំឡេងពិសេសបានផ្អាកបណ្តោះអាសន្នថ្ងៃនេះ។ សូមប្រើម៉ាស៊ីនស្តង់ដារ (Edge) ឬព្យាយាមម្តងទៀតថ្ងៃស្អែក។"
MAX_PACK_CHARS = 20000


def enforce_limits(identity: Identity, engine: str, chars: int) -> None:
    """429 បើអស់កូតា 5 ម៉ោង/សប្តាហ៍ | 503 បើ Admin កំណត់ពិដានចំណាយប្រចាំថ្ងៃហើយដល់ (សារគ្មានតួលេខ $)"""
    allowed, quota_info = check_quota(identity.uid, engine, chars)
    if not allowed:
        raise HTTPException(status_code=429, detail=quota_info)
    if costs.is_paid_upstream(engine) and costs.cap_reached():
        raise HTTPException(status_code=503, detail=CAP_MESSAGE)


async def billed_synthesize(identity: Identity, text: str, engine: str, refresh: bool = False, **kw):
    """Cache hit → ភ្លាមៗ គ្មានកូតា គ្មានចំណាយ | Cache miss → ពិនិត្យកូតា/ពិដាន → upstream → កត់ត្រា
    refresh=True (Re-take) → រំលង cache តែងតែបង្កើតថ្មី (គិតកូតា) ហើយជំនួសសំឡេងក្នុង cache"""
    chars = len(text)
    if refresh or not is_cached(text, engine=engine, **kw):
        enforce_limits(identity, engine, chars)
    audio, hit = await synthesize_cached(text, engine=engine, refresh=refresh, **kw)
    if hit:
        costs.record("saved", engine, chars)
    else:
        log_usage(identity.uid, engine, chars)
        costs.record("spend", engine, chars)
    return audio, hit


def http_error(e: Exception) -> HTTPException:
    if isinstance(e, HTTPException):
        return e
    if isinstance(e, ValueError):
        return HTTPException(status_code=400, detail=str(e))
    if isinstance(e, TTSUpstreamError):
        return HTTPException(status_code=503, detail=str(e), headers={"Retry-After": "30"})
    return HTTPException(status_code=500, detail=f"បំប្លែងសំឡេងបរាជ័យ៖ {str(e)}")


@app.post("/api/tts", tags=["tts"], summary="Synthesize one text to an MP3")
async def generate_tts(req: TTSRequest, identity: Identity = Depends(current_identity)):
    """Returns `audio/mpeg`. Identical requests are served from a cache (no quota, no upstream cost)."""
    api_keys.require_scope(identity, "tts")
    if not identity.verified:
        identity = Identity(req.uid, identity.role, identity.via)  # uid ពី body (មិនទាន់ផ្ទៀងផ្ទាត់)
    prompt_wav = decode_reference_wav(req.prompt_wav_b64) if req.engine == "voxcpm" else None

    try:
        audio_bytes, hit = await billed_synthesize(
            identity, req.text, req.engine,
            refresh=req.fresh,
            voice_key=req.voice,
            rate=req.rate,
            pitch=req.pitch,
            studio=req.studio,
            clone_voice_id=req.clone_voice_id,
            cfg_value=req.cfg_value,
            voice_style=req.voice_style,
            remote_url=await resolve_remote_url(req.colab_url),
            style_prompt=req.style_prompt,
            custom_rules=[(r.find, r.replace) for r in req.custom_rules],
            prompt_wav=prompt_wav,
            prompt_text=req.prompt_text,
        )
        audio_bytes = await master_text_clip(audio_bytes, req.text, req.trim_silence, req.normalize_loudness)
        return Response(
            content=audio_bytes,
            media_type="audio/mpeg",
            headers={"Content-Disposition": 'inline; filename="khmer_tts.mp3"', "X-Cache": "HIT" if hit else "MISS"},
        )
    except Exception as e:
        raise http_error(e)


# ===== Batch / Render Pack =====
class SpeakerVoice(BaseModel):
    """សំឡេងរបស់អ្នកនិយាយម្នាក់ (ជំនួសតម្លៃទូទៅរបស់ request) — ទុកទទេ = ប្រើតម្លៃទូទៅ"""
    voice: Optional[str] = Field(default=None, pattern="^(male|female|narrator)$")
    style_prompt: Optional[str] = Field(default=None, max_length=200, description="Gemini only.")
    rate: Optional[str] = Field(default=None, max_length=10)
    pitch: Optional[str] = Field(default=None, max_length=10)
    cfg_value: Optional[float] = Field(default=None, ge=1.0, le=3.0)
    clone_voice_id: Optional[str] = Field(default=None, max_length=100)


class BatchRequest(BaseModel):
    """Provide EITHER `chunks` (already split) OR `script` (auto-split by punctuation)."""
    chunks: Optional[List[str]] = Field(
        default=None, max_length=MAX_MERGE_CHUNKS,
        description="Ordered list of text chunks, each rendered to one MP3.",
    )
    script: Optional[str] = Field(default=None, max_length=MAX_PACK_CHARS, description="Long script, split automatically.")
    max_chars: int = Field(default=200, ge=50, le=1000, description="Target chunk length when `script` is used.")
    voice: str = Field(default="female", pattern="^(male|female)$")
    rate: str = Field(default=DEFAULT_RATE, description="Speed, e.g. '-5%'.")
    pitch: str = Field(default=DEFAULT_PITCH)
    engine: str = Field(default="standard", pattern="^(standard|google|gemini|voxcpm)$")
    studio: bool = Field(default=True)
    style_prompt: Optional[str] = Field(default=None, max_length=200, description="Gemini only.")
    cfg_value: float = Field(default=2.0, ge=1.0, le=3.0)
    clone_voice_id: Optional[str] = Field(default=None)
    voice_style: Optional[str] = Field(default=None, pattern="^narrator$")
    colab_url: Optional[str] = Field(default=None, max_length=200)
    custom_rules: List[PronunciationRule] = Field(default_factory=list, max_length=100)
    include_spoken_text: bool = Field(default=False, description="Render pack only: add `spoken_text` (the Khmer reading of LaTeX/numbers) to each manifest chunk. `text`, .srt and .vtt keep the raw source.")
    trim_silence: bool = Field(default=False, description="Trim excess leading/trailing silence of each chunk.")
    normalize_loudness: bool = Field(default=False, description="Normalize each chunk and the full voiceover to -14 LUFS.")
    speaker_voices: Optional[Dict[str, SpeakerVoice]] = Field(
        default=None, max_length=MAX_SPEAKERS,
        description=(
            "Multi-speaker dialogue: map a speaker tag name to its voice, e.g. "
            '`{"គ្រូ": {"voice": "male"}, "សិស្ស": {"voice": "female", "style_prompt": "cheerful"}}`. '
            "Lines are tagged `[គ្រូ]: …` in `script` (or in each `chunks` item). Speakers not listed use the request defaults. "
            "Each manifest chunk then carries a `speaker` field."
        ),
    )
    sync_to_local: bool = Field(default=False, description="Also write the pack to a local folder (ADMIN_MODE desktop only).")
    local_dir: Optional[str] = Field(default=None, max_length=300, description=f"Folder inside your home. Default {DEFAULT_EXPORT_DIR}.")


def _batch_plan(req: BatchRequest):
    """ត្រឡប់ (texts, speakers) — speakers ស្របតាម texts (ឈ្មោះ ឬ None) ឬ None បើគ្មានស្លាកអ្នកនិយាយ"""
    if bool(req.chunks) == bool(req.script):
        raise HTTPException(status_code=400, detail="សូមផ្តល់ `chunks` ឬ `script` តែមួយប៉ុណ្ណោះ។")
    if req.speaker_voices and any(not (0 < len(n) <= 30) for n in req.speaker_voices):
        raise HTTPException(status_code=400, detail="ឈ្មោះអ្នកនិយាយត្រូវមាន 1–30 តួអក្សរ។")
    speakers: Optional[List[Optional[str]]] = None
    if req.script:
        prepared = prepare_script(req.script, mode="fast", max_chars=req.max_chars)
        texts, speakers = prepared["chunks"], prepared.get("speakers")
    elif req.speaker_voices:
        # chunks ពហុអ្នកនិយាយ៖ ស្លាកនីមួយៗក្លាយជាកំណាត់ដាច់ដោយឡែក; បន្ទាត់គ្មានស្លាកបន្តអ្នកនិយាយមុន
        texts, speakers, current = [], [], None
        for chunk in req.chunks:
            for name, body in parse_dialogue(chunk):
                current = name or current
                texts.append(body)
                speakers.append(current)
    else:
        texts = [strip_speaker_tags(c).strip() for c in req.chunks]
    pairs = [(t.strip(), speakers[i] if speakers else None) for i, t in enumerate(texts)]
    pairs = [(t, sp) for t, sp in pairs if t]
    if not pairs:
        raise HTTPException(status_code=400, detail="អត្ថបទមិនអាចទទេបានទេ។")
    texts = [t for t, _ in pairs]
    if any(len(t) > 5000 for t in texts) or sum(len(t) for t in texts) > MAX_PACK_CHARS:
        raise HTTPException(status_code=400, detail=f"អត្ថបទវែងពេក (សរុបអតិបរមា {MAX_PACK_CHARS:,} តួអក្សរ)។")
    names = [sp for _, sp in pairs]
    return texts, (names if any(names) else None)


def _batch_texts(req: BatchRequest) -> List[str]:
    return _batch_plan(req)[0]


def _speaker_kw(base: dict, sv: Optional[SpeakerVoice], engine: str) -> dict:
    """ការកំណត់សំឡេងរបស់អ្នកនិយាយ ជំនួសតម្លៃទូទៅ (ដូច applySpeaker ក្នុង Frontend)"""
    if not sv:
        return base
    kw = dict(base)
    if sv.voice:
        kw["voice_key"] = "male" if sv.voice == "narrator" else sv.voice
        kw["voice_style"] = "narrator" if sv.voice == "narrator" else None
    if sv.style_prompt and engine == "gemini":
        kw["style_prompt"] = sv.style_prompt
    for field_name, key in (("rate", "rate"), ("pitch", "pitch"), ("cfg_value", "cfg_value"), ("clone_voice_id", "clone_voice_id")):
        if getattr(sv, field_name) is not None:
            kw[key] = getattr(sv, field_name)
    return kw


async def synthesize_batch(identity: Identity, req: BatchRequest, texts: List[str], speakers: Optional[List[Optional[str]]] = None):
    """បង្កើតគ្រប់កំណាត់ (ស្របគ្នា ≤3) ត្រឡប់ [(audio, cached)] តាមលំដាប់ដើម
    speakers (ស្រេចចិត្ត) + req.speaker_voices → សំឡេងផ្សេងគ្នាតាមអ្នកនិយាយ"""
    base = dict(
        voice_key=req.voice, rate=req.rate, pitch=req.pitch, studio=req.studio,
        clone_voice_id=req.clone_voice_id, cfg_value=req.cfg_value, voice_style=req.voice_style,
        remote_url=await resolve_remote_url(req.colab_url), style_prompt=req.style_prompt,
        custom_rules=[(r.find, r.replace) for r in req.custom_rules],
    )
    voices = req.speaker_voices or {}
    kws = [_speaker_kw(base, voices.get(speakers[i]) if speakers and speakers[i] else None, req.engine) for i in range(len(texts))]
    # ពិនិត្យសរុបមុនចាប់ផ្តើម ដើម្បីកុំចំណាយលុយហើយបរាជ័យពាក់កណ្តាលផ្លូវ (តែកំណាត់ដែលមិនទាន់មាន cache)
    uncached = sum(len(t) for t, kw in zip(texts, kws) if not is_cached(t, engine=req.engine, **kw))
    if uncached:
        enforce_limits(identity, req.engine, uncached)

    semaphore = asyncio.Semaphore(1 if req.engine == "gemini" else 3)  # Gemini free tier ~3 req/នាទី

    async def one(text: str, kw: dict):
        async with semaphore:
            audio, hit = await billed_synthesize(identity, text, req.engine, **kw)
            return await master_text_clip(audio, text, req.trim_silence, req.normalize_loudness), hit

    tasks = [asyncio.ensure_future(one(t, kw)) for t, kw in zip(texts, kws)]
    try:
        return await asyncio.gather(*tasks)
    except BaseException:
        for t in tasks:
            t.cancel()
        raise


@app.post(
    "/api/tts/batch", tags=["tts"], summary="Synthesize many chunks (JSON, base64 MP3 each)",
)
async def tts_batch(req: BatchRequest, identity: Identity = Depends(current_identity)):
    """Returns `{chunks: [{index, text, audio_base64, cached}], cached_count}`. Use `/api/v1/render-pack` for a ready .zip."""
    api_keys.require_scope(identity, "tts")
    texts, speakers = _batch_plan(req)
    try:
        results = await synthesize_batch(identity, req, texts, speakers)
    except Exception as e:
        raise http_error(e)
    return {
        "chunks": [
            {"index": i + 1, "text": t, "audio_base64": base64.b64encode(a).decode("ascii"), "cached": hit,
             **({"speaker": speakers[i]} if speakers else {})}
            for i, (t, (a, hit)) in enumerate(zip(texts, results))
        ],
        "cached_count": sum(1 for _, hit in results if hit),
    }


ZIP_RESPONSE = {
    200: {
        "description": "ZIP: chunks/01.mp3…, full_voiceover.mp3, subtitles.srt, manifest.json (per-chunk durations in ms).",
        "content": {"application/zip": {"schema": {"type": "string", "format": "binary"}}},
    }
}


@app.post(
    "/api/v1/render-pack", tags=["agents"], operation_id="renderPack", responses=ZIP_RESPONSE,
    summary="Render a Khmer voiceover pack (.zip) for video timelines",
)
async def render_pack(req: BatchRequest, request: Request, identity: Identity = Depends(current_identity)):
    """Render `script` (or `chunks`) to Khmer speech and return a .zip with `chunks/01.mp3`…,
    `full_voiceover.mp3`, `subtitles.srt` and `manifest.json`. In the manifest, each chunk has
    `file_duration_ms` (exact length of its MP3, for placing clips on an OpenFilm track),
    and `start_ms`/`end_ms` (position inside `full_voiceover.mp3` / the .srt).
    Dialogue: tag lines `[គ្រូ]: …` and pass `speaker_voices` to give each speaker its own voice; every manifest chunk then has a `speaker`."""
    api_keys.require_scope(identity, "render")
    if not ffmpeg_available():
        raise HTTPException(status_code=500, detail="រកមិនឃើញ FFmpeg នៅលើម៉ាស៊ីន Server ទេ។")
    if req.sync_to_local and not local_export_available(identity, request):
        raise HTTPException(status_code=403, detail="Sync to Local Folder ប្រើបានតែលើម៉ាស៊ីនផ្ទាល់ក្នុងមុខងារ ADMIN_MODE ប៉ុណ្ណោះ។")
    texts, speakers = _batch_plan(req)
    try:
        results = await synthesize_batch(identity, req, texts, speakers)
        meta = {"engine": req.engine, "voice": req.voice, "cached_chunks": sum(1 for _, h in results if h)}
        if speakers:
            meta["speakers"] = list(dict.fromkeys(n for n in speakers if n))
        pack = await build_render_pack(
            [a for a, _ in results], texts, meta, loudnorm=req.normalize_loudness, speakers=speakers,
            include_spoken_text=req.include_spoken_text, engine=req.engine,
        )
    except RuntimeError as e:
        if isinstance(e, TTSUpstreamError):
            raise http_error(e)
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise http_error(e)
    headers = {"Content-Disposition": 'attachment; filename="khmer_render_pack.zip"'}
    if req.sync_to_local:
        headers["X-Saved-To"] = quote(save_pack_locally(pack, req.local_dir, identity, request, "render_pack")["folder"], safe="/")
    return Response(content=pack, media_type="application/zip", headers=headers)


@app.post(
    "/api/tts/batch/zip", tags=["tts"], responses=ZIP_RESPONSE,
    summary="Package already-generated chunk MP3s into one .zip",
)
async def batch_zip(
    files: List[UploadFile] = File(..., description="Chunk MP3s in order."),
    texts: str = Form(..., description="JSON array of the text of each file, same order."),
    bgm: Optional[UploadFile] = File(None, description="Optional background music (MP3/WAV) mixed into full_voiceover.mp3."),
    bgm_volume: float = Form(BGM_DEFAULT_VOLUME_PCT, ge=0, le=100, description="BGM volume, percent."),
    normalize_loudness: bool = Form(False, description="Normalize full_voiceover.mp3 to -14 LUFS."),
    sync_to_local: bool = Form(False, description="Also write the pack to a local folder (ADMIN_MODE desktop only)."),
    local_dir: Optional[str] = Form(None, max_length=300),
    request: Request = None,
    identity: Identity = Depends(current_identity),
):
    """No synthesis (no quota or cost): packs MP3s you already have into the same .zip layout as `/api/v1/render-pack`."""
    api_keys.require_scope(identity, "render")
    if sync_to_local and not local_export_available(identity, request):
        raise HTTPException(status_code=403, detail="Sync to Local Folder ប្រើបានតែលើម៉ាស៊ីនផ្ទាល់ក្នុងមុខងារ ADMIN_MODE ប៉ុណ្ណោះ។")
    try:
        captions = json.loads(texts)
        valid = isinstance(captions, list) and all(isinstance(t, str) for t in captions)
    except ValueError:
        valid = False
    if not valid or len(captions) != len(files) or not files:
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
    bgm_data = await read_bgm(bgm)
    try:
        pack = await build_render_pack(
            clips, captions, bgm=bgm_data, bgm_volume_pct=bgm_volume, loudnorm=normalize_loudness
        )
    except RuntimeError as e:
        raise HTTPException(status_code=400, detail=str(e))
    headers = {"Content-Disposition": 'attachment; filename="khmer_tts_pack.zip"'}
    if sync_to_local:
        headers["X-Saved-To"] = quote(save_pack_locally(pack, local_dir, identity, request, "tts_pack")["folder"], safe="/")
    return Response(content=pack, media_type="application/zip", headers=headers)


@app.get("/api/local-export", include_in_schema=False)
def local_export_config(request: Request, identity: Identity = Depends(current_identity)):
    """Frontend ប្រើដើម្បីដឹងថាបង្ហាញ «Sync to Local Folder» ឬអត់ (Server ជាអ្នកសម្រេច មិនមែន Frontend)"""
    ok = local_export_available(identity, request)
    return {"available": ok, "default_dir": DEFAULT_EXPORT_DIR if ok else None}


@app.post("/api/script/split", tags=["agents"], summary="Split a long script into speakable chunks")
def split_script(req: ScriptPrepareRequest, request: Request, identity: Identity = Depends(current_identity)):
    """`mode="fast"` (default for agents) is rule-based and free. `mode="ai"` uses Gemini and counts against the quota."""
    api_keys.require_scope(identity, "script")
    use_ai = req.mode == "ai" and bool(os.getenv("GEMINI_API_KEY"))
    if use_ai:
        enforce_limits(identity, "gemini", len(req.text))
        check_script_rate_limit(request)
    result = prepare_script(req.text, req.persona, req.custom_instruction, req.max_chars, req.mode)
    if not result["chunks"]:
        raise HTTPException(status_code=400, detail="អត្ថបទមិនអាចទទេបានទេ។")
    if result["mode"] == "gemini":
        log_usage(identity.uid, "gemini", len(req.text))
        costs.record("spend", "gemini", len(req.text))
    return result


# ===== Usage (Admin + Customer ដូចគ្នា — គ្មាន USD) =====
def _pct(used: int, limit: Optional[int]) -> Optional[int]:
    return None if not limit else min(100, int(used * 100 / limit))


@app.get("/api/v1/usage", tags=["agents"], summary="Rolling 5-hour and weekly character usage")
def get_usage(identity: Identity = Depends(current_identity)):
    """Never includes money amounts. `pct_*` is null when the plan is unlimited."""
    _, q = check_quota(identity.uid, "gemini", 0)
    unlimited = bool(q.get("unlimited"))
    used_5h, used_week = q.get("used_5h", 0), q.get("used_week", 0)
    pct_5h, pct_week = _pct(used_5h, q.get("limit_5h")), _pct(used_week, q.get("limit_week"))
    return {
        "plan": q.get("plan", "admin" if identity.is_admin else "free"),
        "role": identity.role,
        "unlimited": unlimited,
        "used_5h": used_5h, "limit_5h": q.get("limit_5h"), "pct_5h": pct_5h,
        "used_week": used_week, "limit_week": q.get("limit_week"), "pct_week": pct_week,
        "source": q.get("source", "firestore"),
        "thresholds": [50, 75, 95],
    }


@app.get("/api/v1/me", tags=["agents"], summary="Who am I (uid, role, key scopes)")
def whoami(identity: Identity = Depends(current_identity)):
    return {"uid": identity.uid, "role": identity.role, "via": identity.via, "scopes": identity.scopes}


# ===== API Key របស់ខ្លួនឯង (Admin និង Customer ដូចគ្នា) =====
class KeyCreateRequest(BaseModel):
    name: str = Field(default="", max_length=60)
    scopes: List[str] = Field(default_factory=lambda: list(api_keys.ALL_SCOPES))


@app.post("/api/v1/keys", tags=["keys"], summary="Create your own API key (shown once)")
def create_api_key(req: KeyCreateRequest, identity: Identity = Depends(key_manager_identity)):
    try:
        return api_keys.create_key(identity.uid, req.name, req.scopes)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/v1/keys", tags=["keys"], summary="List your active API keys (masked)")
def list_api_keys(identity: Identity = Depends(key_manager_identity)):
    return {"keys": api_keys.list_keys(identity.uid), "max_keys": api_keys.MAX_KEYS_PER_USER}


@app.delete("/api/v1/keys/{key_id}", tags=["keys"], summary="Revoke one of your API keys")
def revoke_api_key(key_id: str, identity: Identity = Depends(key_manager_identity)):
    if not api_keys.revoke_key(identity.uid, key_id):
        raise HTTPException(status_code=404, detail="រកមិនឃើញ Key នេះទេ។")
    return {"revoked": key_id}


# ===== Admin ប៉ុណ្ណោះ — ចំណាយ USD, សន្សំ Cache, ពិដានប្រចាំថ្ងៃ, Master keys =====
class CapRequest(BaseModel):
    daily_cap_usd: Optional[float] = Field(default=None, ge=0, le=100000, description="0 ឬ null = គ្មានពិដាន")


@app.get("/api/admin/cost", tags=["admin"], include_in_schema=False)
def admin_cost(_: Identity = Depends(admin_identity)):
    return {**costs.summary(), "master_keys": costs.master_keys_status()}


@app.put("/api/admin/cost/cap", tags=["admin"], include_in_schema=False)
def admin_set_cap(req: CapRequest, _: Identity = Depends(admin_identity)):
    costs.set_daily_cap(req.daily_cap_usd)
    return costs.summary()


# ផ្តល់ឯកសារ Frontend (app.js, style.css) — ដាក់ចុងក្រោយ ដើម្បីកុំបាំង /api/*
if FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND_DIR), name="frontend")
