"""VoxCPM2 TTS Provider — គាំទ្រទាំងការដំណើរការផ្ទាល់លើម៉ាស៊ីន (Local MPS/CUDA/CPU)
និងការហៅតាម Remote API (VOXCPM_API_URL សម្រាប់ Render ឬ Cloud GPU)។

VoxCPM2 បង្កើតសំឡេង 48kHz ដូច្នេះត្រូវបម្លែងតាម FFmpeg (ក្នុង RAM) ទៅជា MP3 (24kHz, 48kbps, mono)
ដើម្បីភ្ជាប់ភាពស្ងាត់ (SILENT_FRAME) និងប្រើ Studio Warmth បានដូចម៉ាស៊ីនផ្សេងទៀត។
"""
import asyncio
import importlib.util
import io
import json
import os
import shutil
import threading
import urllib.error
import urllib.request
from typing import List, Tuple

from .base import TTSProvider
from .standard import FRAME_MS, SILENT_FRAME

DEFAULT_MODEL_ID = "openbmb/VoxCPM2"
FFMPEG_TIMEOUT_S = 30
REMOTE_TIMEOUT_S = 120
MAX_CONCURRENT_REQUESTS = 1

_local_model = None
_model_lock = threading.Lock()


def _api_url() -> str:
    return (os.getenv("VOXCPM_API_URL") or "").strip().rstrip("/")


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


def _voice_design_prompt(voice_key: str) -> str:
    """បំប្លែង male/female ទៅជា Voice Design prompt ឬប្រើការកំណត់ក្នុង .env។"""
    env_key = "VOXCPM_VOICE_MALE" if voice_key == "male" else "VOXCPM_VOICE_FEMALE"
    custom = (os.getenv(env_key) or "").strip()
    if custom:
        return custom
    if voice_key == "male":
        return "A calm, clear, natural adult male voice speaking with warm studio clarity."
    return "A calm, clear, natural adult female voice speaking with warm studio clarity."


def _generate_local_wav(text: str, voice_key: str) -> bytes:
    """បង្កើត WAV 48kHz ផ្ទាល់នៅលើម៉ាស៊ីន (Mac Apple Silicon MPS / GPU / CPU)។"""
    import soundfile as sf  # type: ignore

    model = _get_local_model()
    prompt_wav = (os.getenv("VOXCPM_PROMPT_WAV") or "").strip() or None
    prompt_text = (os.getenv("VOXCPM_PROMPT_TEXT") or "").strip() or None

    # ប្រសិនបើមានឯកសារសំឡេងគំរូ (Voice Cloning) ប្រើវា; បើមិនមានទេ ប្រើ Voice Design
    if prompt_wav and os.path.exists(prompt_wav):
        wav = model.generate(
            text=text,
            prompt_wav_path=prompt_wav,
            prompt_text=prompt_text,
            cfg_value=2.0,
            inference_timesteps=10,
        )
    else:
        styled_text = f"({_voice_design_prompt(voice_key)}){text}"
        wav = model.generate(
            text=styled_text,
            cfg_value=2.0,
            inference_timesteps=10,
        )

    buf = io.BytesIO()
    sample_rate = getattr(getattr(model, "tts_model", None), "sample_rate", 48000)
    sf.write(buf, wav, sample_rate, format="WAV", subtype="PCM_16")
    return buf.getvalue()


def _generate_remote_audio(text: str, voice_key: str) -> bytes:
    """ហៅ VoxCPM2 Remote Server (សម្រាប់ Render ឬ Cloud GPU endpoint)។"""
    url = _api_url()
    payload = {
        "text": text,
        "voice": voice_key,
        "style_prompt": _voice_design_prompt(voice_key),
    }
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
    text: str, voice_key: str, semaphore: asyncio.Semaphore
) -> bytes:
    async with semaphore:
        if _api_url():
            raw_audio = await asyncio.to_thread(_generate_remote_audio, text, voice_key)
        else:
            raw_audio = await asyncio.to_thread(_generate_local_wav, text, voice_key)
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
    ) -> bytes:
        semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)
        clips = await asyncio.gather(
            *(_synthesize_segment(text, voice_key, semaphore) for text, _ in segments)
        )
        output = bytearray()
        for clip, (_, pause) in zip(clips, segments):
            output.extend(clip)
            output.extend(SILENT_FRAME * round(pause / FRAME_MS))
        return bytes(output)
