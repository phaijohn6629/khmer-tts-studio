"""Google Cloud Text-to-Speech (REST) — ត្រូវការ GOOGLE_TTS_API_KEY ក្នុង backend/.env។
ការផ្អាកធ្វើតាម SSML <break> ហើយមិនត្រូវការ library បន្ថែម (ប្រើ urllib ក្នុង thread)។
"""
import asyncio
import base64
import json
import os
import re
import urllib.error
import urllib.request
from html import escape
from typing import List, Tuple

from .base import TTSProvider

API_URL = "https://texttospeech.googleapis.com/v1/text:synthesize"
REQUEST_TIMEOUT_S = 60
# SSML មួយអាចមានអតិបរមា 5000 bytes — បំបែកជាច្រើនសំណើបើវែងពេក ហើយភ្ជាប់ MP3 ត្រង់ៗ
MAX_SSML_CHARS = 1500


def _voice_name(voice_key: str) -> str:
    # ឈ្មោះសំឡេងកំណត់ក្នុង .env ព្រោះបញ្ជីសំឡេងខ្មែររបស់ Google អាចផ្លាស់ប្តូរ
    default = os.getenv("GOOGLE_TTS_VOICE_FEMALE") or "km-KH-Standard-A"
    if voice_key == "male":
        return os.getenv("GOOGLE_TTS_VOICE_MALE") or default
    return default


def _speaking_rate(rate: str) -> float:
    match = re.fullmatch(r"([+-]\d+)%", rate.strip())
    value = 1 + int(match.group(1)) / 100 if match else 1.0
    return min(4.0, max(0.25, value))


def _pitch_semitones(pitch: str) -> float:
    # edge-tts ប្រើ Hz ចំណែក Google ប្រើ semitone — ប៉ាន់ស្មាន 5Hz ≈ 1 semitone
    match = re.fullmatch(r"([+-]\d+)Hz", pitch.strip())
    return min(20.0, max(-20.0, int(match.group(1)) / 5)) if match else 0.0


def _build_ssml_parts(segments: List[Tuple[str, int]]) -> List[str]:
    parts, current = [], ""
    for text, pause in segments:
        piece = escape(text)
        if pause:
            piece += f'<break time="{pause}ms"/>'
        if current and len(current) + len(piece) > MAX_SSML_CHARS:
            parts.append(current)
            current = ""
        current += piece
    if current:
        parts.append(current)
    return [f"<speak>{p}</speak>" for p in parts]


def _post(payload: dict, api_key: str) -> bytes:
    request = urllib.request.Request(
        API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Goog-Api-Key": api_key},
    )
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_S) as resp:
            body = json.load(resp)
    except urllib.error.HTTPError as err:
        try:
            detail = json.load(err).get("error", {}).get("message", "")
        except Exception:
            detail = ""
        raise RuntimeError(f"Google TTS បរាជ័យ ({err.code}) {detail}".strip()) from None
    return base64.b64decode(body["audioContent"])


class GoogleProvider(TTSProvider):
    name = "google"

    def is_configured(self) -> bool:
        return bool(os.getenv("GOOGLE_TTS_API_KEY"))

    async def synthesize(
        self,
        segments: List[Tuple[str, int]],
        voice_key: str,
        rate: str,
        pitch: str,
        volume: str = "+0%",
    ) -> bytes:
        api_key = os.getenv("GOOGLE_TTS_API_KEY", "")
        voice = _voice_name(voice_key)
        config = {
            "audioEncoding": "MP3",
            "speakingRate": _speaking_rate(rate),
            "pitch": _pitch_semitones(pitch),
        }
        audio = bytearray()
        for ssml in _build_ssml_parts(segments):
            payload = {
                "input": {"ssml": ssml},
                "voice": {"languageCode": "km-KH", "name": voice},
                "audioConfig": config,
            }
            audio.extend(await asyncio.to_thread(_post, payload, api_key))
        return bytes(audio)
