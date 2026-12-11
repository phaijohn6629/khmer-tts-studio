"""VoxCPM2 TTS Provider — គាំទ្រទាំង Voice Cloning និង Voice Design
លើម៉ាស៊ីនផ្ទាល់ (Local MPS/CUDA/CPU) និង Remote Cloud GPU (VOXCPM_API_URL)។
"""
import asyncio
import base64
import importlib.util
import io
import json
import os
import re
import shutil
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import List, Optional, Tuple

from .base import TTSProvider
from .standard import FRAME_MS, SILENT_FRAME

DEFAULT_MODEL_ID = "openbmb/VoxCPM2"
FFMPEG_TIMEOUT_S = 30
REMOTE_TIMEOUT_S = 120
MAX_CONCURRENT_REQUESTS = 1
UPLOADED_VOICES_DIR = Path(__file__).resolve().parent.parent / "uploaded_voices"

_local_model = None
_model_lock = threading.Lock()


def _api_url() -> str:
    return (os.getenv("VOXCPM_API_URL") or "").strip().rstrip("/")


# ម៉ាស៊ីនបម្រើ Tunnel ដែលអនុញ្ញាតឲ្យ Frontend ផ្ញើ URL មក (ការពារ SSRF)
ALLOWED_TUNNEL_SUFFIXES = (
    ".trycloudflare.com", ".ngrok-free.app", ".ngrok-free.dev", ".ngrok.io",
    ".loca.lt", ".modal.run", ".pinggy.link", ".pinggy.io", ".googleusercontent.com",
    ".lhr.life", ".localhost.run",
)


def validate_remote_url(url: Optional[str]) -> Optional[str]:
    """ត្រឡប់ URL ដែលសុវត្ថិភាព (https + tunnel ដែលអនុញ្ញាត) ឬ None បើមិនត្រឹមត្រូវ។"""
    from urllib.parse import urlparse

    if not url:
        return None
    try:
        parsed = urlparse(url.strip())
    except ValueError:
        return None
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not host.endswith(ALLOWED_TUNNEL_SUFFIXES):
        return None
    return f"{parsed.scheme}://{parsed.netloc}"


# ===== Auto-Sync៖ អាន tunnel URL ថ្មីពី Gist / Google Drive (COLAB_AUTO_SYNC_URL) =====
AUTO_SYNC_TTL_S = 30
AUTO_SYNC_MAX_BYTES = 4096
_auto_sync_cache: Tuple[float, Optional[str]] = (float("-inf"), None)


def _fetch_auto_sync_url() -> Optional[str]:
    source = (os.getenv("COLAB_AUTO_SYNC_URL") or "").strip()
    if not source.startswith("https://"):
        return None
    try:
        req = urllib.request.Request(source, headers={"User-Agent": "khmer-tts-studio"})
        with urllib.request.urlopen(req, timeout=6) as resp:
            body = resp.read(AUTO_SYNC_MAX_BYTES).decode("utf-8", errors="ignore")
    except Exception:
        return None
    # ខ្លឹមសារឯកសារមិនអាចទុកចិត្តបាន — URL ដែលរកឃើញត្រូវឆ្លងកាត់ validate_remote_url ដូចគ្នា
    for match in re.finditer(r"https://[^\s\"'<>]+", body):
        safe = validate_remote_url(match.group(0))
        if safe:
            return safe
    return None


async def auto_sync_url() -> Optional[str]:
    """tunnel URL បច្ចុប្បន្នពី COLAB_AUTO_SYNC_URL (cache ៣០ វិនាទី) ឬ None។"""
    global _auto_sync_cache
    if not (os.getenv("COLAB_AUTO_SYNC_URL") or "").strip():
        return None
    cached_at, cached = _auto_sync_cache
    if time.monotonic() - cached_at < AUTO_SYNC_TTL_S:
        return cached
    found = await asyncio.to_thread(_fetch_auto_sync_url)
    _auto_sync_cache = (time.monotonic(), found)
    return found


async def resolve_remote_url(manual_url: Optional[str]) -> Optional[str]:
    """URL ដៃពី UI មុន → បើគ្មាន Auto-Sync → (ហៅអ្នកប្រើ ប្រើ VOXCPM_API_URL ក្នុង .env)។"""
    if manual_url:
        return validate_remote_url(manual_url)
    return await auto_sync_url()


def _api_key() -> str:
    return (os.getenv("VOXCPM_API_KEY") or "").strip()


def _model_id() -> str:
    return (os.getenv("VOXCPM_MODEL_ID") or "").strip() or DEFAULT_MODEL_ID


def _has_local_package() -> bool:
    return importlib.util.find_spec("voxcpm") is not None


def _get_local_model():
    """ផ្ទុកម៉ូដែល VoxCPM2 តែម្តងគត់ក្នុង RAM/VRAM (Lazy Singleton)។"""
    global _local_model
    if _local_model is not None:
        return _local_model
    with _model_lock:
        if _local_model is None:
            from voxcpm import VoxCPM  # type: ignore

            _local_model = VoxCPM.from_pretrained(_model_id())
    return _local_model


def _voice_design_prompt(voice_key: str, voice_style: Optional[str] = None) -> str:
    """បំប្លែង male/female ទៅជា Voice Design prompt ឬប្រើការកំណត់ក្នុង .env។"""
    env_key = "VOXCPM_VOICE_MALE" if voice_key == "male" else "VOXCPM_VOICE_FEMALE"
    custom = (os.getenv(env_key) or "").strip()
    if voice_style == "narrator":
        return "A deep, steady, warm documentary narrator voice with measured pacing and clear articulation."
    if custom:
        return custom
    if voice_key == "male":
        return "A calm, clear, natural adult male voice speaking with warm studio clarity."
    return "A calm, clear, natural adult female voice speaking with warm studio clarity."


def _resolve_clone_voice(clone_voice_id: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
    """ស្វែងរកឯកសារសំឡេងគំរូ (.wav) និង prompt_text ពី clone_voice_id ឬ .env។"""
    if clone_voice_id and re.match(r"^vc_[a-f0-9]{10}$", clone_voice_id):
        wav_path = UPLOADED_VOICES_DIR / f"{clone_voice_id}.wav"
        meta_path = UPLOADED_VOICES_DIR / f"{clone_voice_id}.json"
        if wav_path.exists():
            prompt_text = None
            if meta_path.exists():
                try:
                    meta = json.loads(meta_path.read_text(encoding="utf-8"))
                    prompt_text = (meta.get("prompt_text") or "").strip() or None
                except Exception:
                    prompt_text = None
            return str(wav_path), prompt_text

    env_wav = (os.getenv("VOXCPM_PROMPT_WAV") or "").strip() or None
    env_text = (os.getenv("VOXCPM_PROMPT_TEXT") or "").strip() or None
    if env_wav and os.path.exists(env_wav):
        return env_wav, env_text
    return None, None


DEFAULT_PROMPT_TEXT = "សួស្តីប្អូនៗ ថ្ងៃនេះយើងសិក្សាមេរៀនថ្មីជាមួយគ្នា។"


def _generate_local_wav(
    text: str,
    voice_key: str,
    clone_voice_id: Optional[str] = None,
    cfg_value: float = 2.0,
    voice_style: Optional[str] = None,
    prompt_wav_bytes: Optional[bytes] = None,
    prompt_text: Optional[str] = None,
) -> bytes:
    """បង្កើត WAV 48kHz ផ្ទាល់នៅលើម៉ាស៊ីន (Mac Apple Silicon MPS / GPU / CPU)។"""
    import soundfile as sf  # type: ignore

    model = _get_local_model()

    def clone(path: str, transcript: Optional[str]):
        return model.generate(
            text=text,
            prompt_wav_path=path,
            prompt_text=(transcript or "").strip() or DEFAULT_PROMPT_TEXT,
            cfg_value=cfg_value,
            inference_timesteps=10,
        )

    saved_wav, saved_text = _resolve_clone_voice(clone_voice_id)

    if prompt_wav_bytes:
        # ម៉ូដែលទទួលតែផ្លូវឯកសារ → ឯកសារបណ្តោះអាសន្ន លុបភ្លាមក្រោយប្រើ
        with tempfile.NamedTemporaryFile(suffix=".wav") as tmp:
            tmp.write(prompt_wav_bytes)
            tmp.flush()
            wav = clone(tmp.name, prompt_text)
    elif saved_wav and os.path.exists(saved_wav):
        wav = clone(saved_wav, saved_text)
    else:
        styled_text = f"({_voice_design_prompt(voice_key, voice_style)}){text}"
        wav = model.generate(
            text=styled_text,
            cfg_value=cfg_value,
            inference_timesteps=10,
        )

    buf = io.BytesIO()
    sample_rate = getattr(getattr(model, "tts_model", None), "sample_rate", 48000)
    sf.write(buf, wav, sample_rate, format="WAV", subtype="PCM_16")
    return buf.getvalue()


def _generate_remote_audio(
    text: str,
    voice_key: str,
    clone_voice_id: Optional[str] = None,
    cfg_value: float = 2.0,
    voice_style: Optional[str] = None,
    remote_url: Optional[str] = None,
    prompt_wav_bytes: Optional[bytes] = None,
    prompt_text: Optional[str] = None,
) -> bytes:
    """ហៅ VoxCPM2 Remote Server (សម្រាប់ Render ឬ Cloud GPU endpoint)។"""
    url = remote_url or _api_url()
    if not prompt_wav_bytes:
        saved_wav, prompt_text = _resolve_clone_voice(clone_voice_id)
        if saved_wav and os.path.exists(saved_wav):
            prompt_wav_bytes = Path(saved_wav).read_bytes()
    payload = {
        "text": text,
        "voice": voice_key,
        "style_prompt": _voice_design_prompt(voice_key, voice_style),
        "cfg_value": cfg_value,
    }
    if prompt_wav_bytes:
        payload["prompt_wav_b64"] = base64.b64encode(prompt_wav_bytes).decode("ascii")
        payload["prompt_text"] = (prompt_text or "").strip() or DEFAULT_PROMPT_TEXT

    headers = {"Content-Type": "application/json"}
    if _api_key():
        headers["Authorization"] = f"Bearer {_api_key()}"

    req = urllib.request.Request(
        f"{url}/synthesize" if not url.endswith("/synthesize") else url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
    )
    try:
        with urllib.request.urlopen(req, timeout=REMOTE_TIMEOUT_S) as resp:
            return resp.read()
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", errors="ignore")[:200]
        raise RuntimeError(f"VoxCPM2 API បរាជ័យ ({err.code}) {detail}".strip()) from None
    except Exception as err:
        raise RuntimeError(f"មិនអាចភ្ជាប់ទៅ VoxCPM2 API បានទេ៖ {err}") from None


async def _audio_to_mp3(audio_bytes: bytes) -> bytes:
    """បម្លែង WAV/PCM 48kHz ទៅជា MP3 (24kHz, 48kbps, mono) តាម FFmpeg ក្នុង RAM។"""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError(
            "ម៉ាស៊ីន VoxCPM2 ត្រូវការ FFmpeg ដើម្បីបម្លែងសំឡេងជា MP3 ប៉ុន្តែរកមិនឃើញ FFmpeg ទេ។"
        )
    proc = await asyncio.create_subprocess_exec(
        ffmpeg, "-hide_banner", "-loglevel", "error",
        "-i", "pipe:0",
        "-c:a", "libmp3lame", "-b:a", "48k", "-ar", "24000", "-ac", "1",
        "-f", "mp3", "pipe:1",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        out, _ = await asyncio.wait_for(proc.communicate(audio_bytes), FFMPEG_TIMEOUT_S)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        raise RuntimeError("FFmpeg ប្រើពេលយូរពេក ពេលបម្លែងសំឡេង VoxCPM2។") from None
    if proc.returncode != 0 or not out:
        raise RuntimeError("FFmpeg បម្លែងសំឡេង VoxCPM2 ជា MP3 មិនបានទេ។")
    return out


async def _synthesize_segment(
    text: str,
    voice_key: str,
    semaphore: asyncio.Semaphore,
    clone_voice_id: Optional[str] = None,
    cfg_value: float = 2.0,
    voice_style: Optional[str] = None,
    remote_url: Optional[str] = None,
    prompt_wav: Optional[bytes] = None,
    prompt_text: Optional[str] = None,
) -> bytes:
    async with semaphore:
        if remote_url or _api_url():
            raw_audio = await asyncio.to_thread(
                _generate_remote_audio, text, voice_key, clone_voice_id,
                cfg_value, voice_style, remote_url, prompt_wav, prompt_text,
            )
        else:
            raw_audio = await asyncio.to_thread(
                _generate_local_wav, text, voice_key, clone_voice_id,
                cfg_value, voice_style, prompt_wav, prompt_text,
            )
    return await _audio_to_mp3(raw_audio)


class VoxCPMProvider(TTSProvider):
    name = "voxcpm"

    def is_configured(self) -> bool:
        return bool(_api_url()) or _has_local_package()

    async def synthesize(
        self,
        segments: List[Tuple[str, int]],
        voice_key: str,
        rate: str,
        pitch: str,
        volume: str = "+0%",
        clone_voice_id: Optional[str] = None,
        cfg_value: float = 2.0,
        voice_style: Optional[str] = None,
        remote_url: Optional[str] = None,
        prompt_wav: Optional[bytes] = None,
        prompt_text: Optional[str] = None,
    ) -> bytes:
        semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)
        clips = await asyncio.gather(
            *(
                _synthesize_segment(
                    text, voice_key, semaphore, clone_voice_id,
                    cfg_value, voice_style, remote_url, prompt_wav, prompt_text,
                )
                for text, _ in segments
            )
        )
        output = bytearray()
        for clip, (_, pause) in zip(clips, segments):
            output.extend(clip)
            output.extend(SILENT_FRAME * round(pause / FRAME_MS))
        return bytes(output)
