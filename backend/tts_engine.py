"""ចំណុចចូលតែមួយសម្រាប់ការបំប្លែងអត្ថបទ → សំឡេង។
Pipeline: normalize → ផ្អាកតាមកំណាត់ → provider (standard/google/gemini) → Studio Warmth (ស្រេចចិត្ត)
ការប្រើម៉ាស៊ីន TTS ពិតប្រាកដនៅក្នុង providers/ ប៉ុណ្ណោះ។
"""
from dotenv import load_dotenv

from audio_post import apply_studio_warmth
from providers import DEFAULT_ENGINE, get_provider
from text_processor import normalize_math_and_numbers, split_pause_segments

load_dotenv()  # អាន backend/.env (API keys)

# តម្លៃលំនាំដើមដែលស្ងប់ និងមិនសូវដូចរ៉ូបូត (Frontend អាចកំណត់ជំនួសបាន)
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
) -> bytes:
    """
    បំប្លែងអត្ថបទខ្មែរទៅជាសំឡេង MP3 (ជា bytes ក្នុង RAM)។
    - voice_key: 'male' ឬ 'female'
    - rate: ល្បឿន ឧ. '-10%', '+0%', '+20%'
    - pitch: សំឡេងធ្ងន់/ស្រាល ឧ. '-5Hz', '+0Hz', '+5Hz'
    - volume: កម្រិតឮ ឧ. '+0%', '+10%'
    - studio: ប្រើ Studio Warmth តាម FFmpeg (បើមាន)
    - engine: 'standard' (edge-tts), 'google' ឬ 'gemini'
    """
    provider = get_provider(engine)
    segments = split_pause_segments(normalize_math_and_numbers(text, engine))

    if not segments:
        raise ValueError("អត្ថបទមិនអាចទទេបានទេ។")

    audio = await provider.synthesize(segments, voice_key, rate, pitch, volume)
    return await apply_studio_warmth(audio) if studio else audio
