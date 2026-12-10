"""ចំណុចចូលតែមួយសម្រាប់ការបំប្លែងអត្ថបទ → សំឡេង។
Pipeline: normalize → ផ្អាកតាមកំណាត់ → provider (standard/google/gemini/voxcpm) → Studio Warmth
"""
from typing import Optional

from dotenv import load_dotenv

from audio_post import apply_studio_warmth
from providers import DEFAULT_ENGINE, get_provider
from text_processor import normalize_math_and_numbers, split_pause_segments

load_dotenv()  # អាន backend/.env (API keys)

DEFAULT_RATE = "-5%"
DEFAULT_PITCH = "-2Hz"


async def synthesize_khmer_speech(
    text: str,
    voice_key: str = "female",
    rate: str = DEFAULT_RATE,
    pitch: str = DEFAULT_PITCH,
    volume: str = "+0%",
    studio: bool = False,
    engine: str = DEFAULT_ENGINE,
    clone_voice_id: Optional[str] = None,
    cfg_value: float = 2.0,
    voice_style: Optional[str] = None,
    remote_url: Optional[str] = None,
) -> bytes:
    """បំប្លែងអត្ថបទខ្មែរទៅជាសំឡេង MP3 (ជា bytes ក្នុង RAM)។"""
    provider = get_provider(engine)
    segments = split_pause_segments(normalize_math_and_numbers(text, engine))

    if not segments:
        raise ValueError("អត្ថបទមិនអាចទទេបានទេ។")

    if engine == "voxcpm":
        audio = await provider.synthesize(
            segments, voice_key, rate, pitch, volume,
            clone_voice_id=clone_voice_id, cfg_value=cfg_value,
            voice_style=voice_style, remote_url=remote_url,
        )
    else:
        audio = await provider.synthesize(segments, voice_key, rate, pitch, volume)
    return await apply_studio_warmth(audio) if studio else audio
