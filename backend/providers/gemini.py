"""Gemini TTS (REST) — ត្រូវការ GEMINI_API_KEY ក្នុង backend/.env។
Gemini ត្រឡប់ PCM ឆៅ (s16le, 24kHz, mono) ដូច្នេះត្រូវបម្លែងជា MP3 តាម FFmpeg (ក្នុង RAM)
ក្នុងទម្រង់ដូច edge-tts (24kHz, 48kbps, mono) ដើម្បីភ្ជាប់ភាពស្ងាត់ និងប្រើ Studio Warmth បាន។
"""
import asyncio
import base64
import json
import os
import re
import shutil
import time
import urllib.error
import urllib.request
from typing import List, Tuple

from .base import TTSProvider
from .standard import FRAME_MS, SILENT_FRAME

API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_MODEL = "gemini-3.8-flash-tts"
DEFAULT_VOICE = "Cruz"
REQUEST_TIMEOUT_S = 90
FFMPEG_TIMEOUT_S = 30
# Free tier ដាក់កំណត់ ~3 សំណើ/នាទី — ហៅម្តងមួយៗ ហើយរង់ចាំតាម "retry in Ns" ពេលជួប 429
MAX_CONCURRENT_REQUESTS = 1
MAX_429_RETRIES = 3
RETRY_BUFFER_S = 1.5
MAX_RETRY_WAIT_S = 70
DEFAULT_RETRY_WAIT_S = 20


def _model() -> str:
    return (os.getenv("GEMINI_TTS_MODEL") or "").strip() or DEFAULT_MODEL


def _voice() -> str:
    return (os.getenv("GEMINI_TTS_VOICE") or "").strip() or DEFAULT_VOICE


def _post(text: str, api_key: str) -> bytes:
    """ហៅ Gemini ហើយត្រឡប់ PCM ឆៅ។"""
    payload = {
        "contents": [{"parts": [{"text": text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": _voice()}}
            },
        },
    }
    request = urllib.request.Request(
        f"{API_BASE}/{_model()}:generateContent",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
    )
    for attempt in range(MAX_429_RETRIES + 1):
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_S) as resp:
                body = json.load(resp)
            break
        except urllib.error.HTTPError as err:
            try:
                detail = json.load(err).get("error", {}).get("message", "")
            except Exception:
                detail = ""
            if err.code == 429 and attempt < MAX_429_RETRIES:
                match = re.search(r"retry in ([\d.]+)s", detail)
                wait = float(match.group(1)) if match else DEFAULT_RETRY_WAIT_S
                time.sleep(min(MAX_RETRY_WAIT_S, wait + RETRY_BUFFER_S))
                continue
            raise RuntimeError(f"Gemini TTS បរាជ័យ ({err.code}) {detail}".strip()) from None
    try:
        for part in body["candidates"][0]["content"]["parts"]:
            if "inlineData" in part:
                return base64.b64decode(part["inlineData"]["data"])
    except (KeyError, IndexError, TypeError):
        pass
    raise RuntimeError("Gemini TTS មិនបានត្រឡប់សំឡេងទេ។")


async def _pcm_to_mp3(pcm: bytes) -> bytes:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError(
            "ម៉ាស៊ីន Gemini ត្រូវការ FFmpeg ដើម្បីបម្លែងសំឡេងជា MP3 ប៉ុន្តែរកមិនឃើញ FFmpeg នៅលើម៉ាស៊ីនបម្រើទេ។"
        )
    proc = await asyncio.create_subprocess_exec(
        ffmpeg, "-hide_banner", "-loglevel", "error",
        "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", "pipe:0",
        "-c:a", "libmp3lame", "-b:a", "48k", "-ar", "24000", "-ac", "1",
        "-f", "mp3", "pipe:1",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        out, _ = await asyncio.wait_for(proc.communicate(pcm), FFMPEG_TIMEOUT_S)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        raise RuntimeError("FFmpeg ប្រើពេលយូរពេក ពេលបម្លែងសំឡេង។") from None
    if proc.returncode != 0 or not out:
        raise RuntimeError("FFmpeg បម្លែងសំឡេង Gemini ជា MP3 មិនបានទេ។")
    return out


async def _synthesize_segment(text: str, api_key: str, semaphore: asyncio.Semaphore) -> bytes:
    async with semaphore:
        pcm = await asyncio.to_thread(_post, text, api_key)
    return await _pcm_to_mp3(pcm)


class GeminiProvider(TTSProvider):
    name = "gemini"

    def is_configured(self) -> bool:
        return bool((os.getenv("GEMINI_API_KEY") or "").strip())

    async def synthesize(
        self,
        segments: List[Tuple[str, int]],
        voice_key: str,
        rate: str,
        pitch: str,
        volume: str = "+0%",
    ) -> bytes:
        # Gemini មិនមានប៉ារ៉ាម៉ែត្រ rate/pitch/voice male-female ទេ — សំឡេង/សំនៀងកំណត់ដោយ GEMINI_TTS_VOICE ប៉ុណ្ណោះ (មិនបញ្ជូនសេចក្តីណែនាំស្ទីលទេ ព្រោះម៉ូដែលអានវាចេញសំឡេង)
        api_key = os.environ["GEMINI_API_KEY"].strip()
        semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)
        clips = await asyncio.gather(
            *(_synthesize_segment(text, api_key, semaphore) for text, _ in segments)
        )
        output = bytearray()
        for clip, (_, pause) in zip(clips, segments):
            output.extend(clip)
            output.extend(SILENT_FRAME * round(pause / FRAME_MS))
        return bytes(output)
