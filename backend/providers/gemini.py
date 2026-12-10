"""Gemini TTS (REST) — ត្រូវការ GEMINI_API_KEY ក្នុង backend/.env។
Gemini ត្រឡប់សំឡេង s16le, 24kHz, mono (PCM ឆៅ ឬរុំក្នុង WAV) ដូច្នេះត្រូវបម្លែងជា MP3 តាម FFmpeg (ក្នុង RAM)
ក្នុងទម្រង់ដូច edge-tts (24kHz, 48kbps, mono) ដើម្បីភ្ជាប់ភាពស្ងាត់ និងប្រើ Studio Warmth បាន។
"""
import asyncio
import base64
import json
import math
import os
import re
import shutil
import sys
import time
import urllib.error
import urllib.request
from array import array
from typing import List, Optional, Tuple

from .base import TTSProvider
from .standard import FRAME_MS, SILENT_FRAME

API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
INTERACTIONS_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
MAX_STYLE_CHARS = 200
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
# ការពារសំឡេង "ឆេក" នៅដើម និងចុងកំណាត់
SAMPLE_RATE = 24000
FADE_IN_MS = 20
FADE_OUT_MS = 30
LEAD_SILENCE_MS = 60
TAIL_SILENCE_MS = 100


def _model() -> str:
    return (os.getenv("GEMINI_TTS_MODEL") or "").strip() or DEFAULT_MODEL


def _voice() -> str:
    return (os.getenv("GEMINI_TTS_VOICE") or "").strip() or DEFAULT_VOICE


def _build_request(text: str, style: Optional[str]) -> Tuple[str, dict]:
    """
    គ្មានស្ទីល → generateContent។ មានស្ទីល → Interactions API ដែលមានវាល speech_metadata.style
    ដាច់ដោយឡែក។ កុំដាក់ការណែនាំចូលក្នុងអត្ថបទ ព្រោះម៉ូដែលនឹងអានវាចេញសំឡេង។
    """
    if not style:
        return f"{API_BASE}/{_model()}:generateContent", {
            "contents": [{"parts": [{"text": text}]}],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {
                    "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": _voice()}}
                },
            },
        }
    return INTERACTIONS_URL, {
        "model": _model(),
        "input": [{
            "type": "user_input",
            "content": [{
                "type": "text",
                "text": text,
                "annotations": [{"type": "speech_metadata", "style": style}],
            }],
        }],
        "response_format": {"type": "audio"},
        "generation_config": {"speech_config": [{"voice": _voice()}]},
    }


def _audio_from_response(body: dict) -> bytes:
    """ស្រង់សំឡេងពីចម្លើយ generateContent ឬ Interactions។"""
    try:
        if "steps" in body:
            for step in body["steps"]:
                if step.get("type") == "model_output":
                    for item in step.get("content", []):
                        if item.get("type") == "audio":
                            return base64.b64decode(item["data"])
        else:
            for part in body["candidates"][0]["content"]["parts"]:
                if "inlineData" in part:
                    return base64.b64decode(part["inlineData"]["data"])
    except (KeyError, IndexError, TypeError):
        pass
    raise RuntimeError("Gemini TTS មិនបានត្រឡប់សំឡេងទេ។")


def _post(text: str, api_key: str, style: Optional[str] = None) -> bytes:
    """ហៅ Gemini ហើយត្រឡប់ទិន្នន័យសំឡេង (PCM ឆៅ ឬ WAV)។"""
    url, payload = _build_request(text, style)
    request = urllib.request.Request(
        url,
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
    return _audio_from_response(body)


def _extract_pcm(audio: bytes) -> bytes:
    """បើជា WAV ត្រឡប់តែ chunk "data" — header និង metadata (ឧ. C2PA) បើចាក់ជាសំឡេង នឹងឮ "ឆេកៗ"។"""
    if audio[:4] != b"RIFF" or audio[8:12] != b"WAVE":
        return audio
    pos = 12
    while pos + 8 <= len(audio):
        size = int.from_bytes(audio[pos + 4 : pos + 8], "little")
        if audio[pos : pos + 4] == b"data":
            return audio[pos + 8 : pos + 8 + size]
        pos += 8 + size + size % 2  # chunk ទំហំសេស មាន byte បំពេញមួយ
    raise RuntimeError("Gemini TTS ត្រឡប់ឯកសារ WAV ដែលគ្មានទិន្នន័យសំឡេង។")


def _clean_pcm(pcm: bytes) -> bytes:
    """ដក DC offset → fade ដើម/ចុង (cosine) → បន្ថែមភាពស្ងាត់សុទ្ធនៅសងខាង (PCM s16le mono)។"""
    samples = array("h")
    samples.frombytes(pcm[: len(pcm) - len(pcm) % 2])
    if not samples:
        return b""
    if sys.byteorder == "big":
        samples.byteswap()

    mean = sum(samples) / len(samples)
    samples = array("h", (max(-32768, min(32767, round(x - mean))) for x in samples))

    # fade ចាប់ពី 0 នៅ sample ដំបូង ហើយបញ្ចប់ត្រង់ 0 នៅ sample ចុងក្រោយ
    for duration_ms, from_end in ((FADE_IN_MS, False), (FADE_OUT_MS, True)):
        length = min(SAMPLE_RATE * duration_ms // 1000, len(samples))
        for i in range(length):
            gain = 0.5 - 0.5 * math.cos(math.pi * i / length)
            index = -1 - i if from_end else i
            samples[index] = round(samples[index] * gain)

    if sys.byteorder == "big":
        samples.byteswap()
    lead = bytes(SAMPLE_RATE * LEAD_SILENCE_MS // 1000 * 2)
    tail = bytes(SAMPLE_RATE * TAIL_SILENCE_MS // 1000 * 2)
    return lead + samples.tobytes() + tail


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
        # គ្មាន ID3/Xing header ព្រោះកំណាត់ត្រូវភ្ជាប់គ្នា (header ទាំងនេះបង្កសំឡេងរំខាន ឬរយៈពេលខុស)
        "-write_xing", "0", "-id3v2_version", "0",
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


async def _synthesize_segment(
    text: str, api_key: str, semaphore: asyncio.Semaphore, style: Optional[str] = None
) -> bytes:
    async with semaphore:
        pcm = await asyncio.to_thread(_post, text, api_key, style)
    return await _pcm_to_mp3(_clean_pcm(_extract_pcm(pcm)))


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
        style_prompt: Optional[str] = None,
    ) -> bytes:
        # Gemini មិនមានប៉ារ៉ាម៉ែត្រ rate/pitch/voice male-female ទេ — សំឡេងកំណត់ដោយ GEMINI_TTS_VOICE ហើយសំនៀងដោយ style_prompt
        style = " ".join((style_prompt or "").split())[:MAX_STYLE_CHARS] or None
        api_key = os.environ["GEMINI_API_KEY"].strip()
        semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)
        clips = await asyncio.gather(
            *(_synthesize_segment(text, api_key, semaphore, style) for text, _ in segments)
        )
        output = bytearray()
        for index, (clip, (_, pause)) in enumerate(zip(clips, segments)):
            output.extend(clip)
            # ដកភាពស្ងាត់ដែលបានបន្ថែមក្នុងកំណាត់រួចហើយ ដើម្បីរក្សារយៈពេលផ្អាកដដែល
            padding = TAIL_SILENCE_MS + (LEAD_SILENCE_MS if index + 1 < len(clips) else 0)
            output.extend(SILENT_FRAME * max(0, round((pause - padding) / FRAME_MS)))
        return bytes(output)
