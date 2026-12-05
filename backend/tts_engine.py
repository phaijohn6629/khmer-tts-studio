import edge_tts
from text_processor import normalize_math_and_numbers, split_text_chunks

# បញ្ជីសំឡេងខ្មែរស្តង់ដារ
KHMER_VOICES = {
    "male": "km-KH-PisethNeural",
    "female": "km-KH-SreymomNeural",
}


async def synthesize_khmer_speech(
    text: str,
    voice_key: str = "female",
    rate: str = "+0%",
    pitch: str = "+0Hz",
    volume: str = "+0%",
) -> bytes:
    """
    បំប្លែងអត្ថបទខ្មែរទៅជាសំឡេង MP3 (ជា bytes ក្នុង RAM)។
    - voice_key: 'male' ឬ 'female'
    - rate: ល្បឿន ឧ. '-10%', '+0%', '+20%'
    - pitch: សំឡេងធ្ងន់/ស្រាល ឧ. '-5Hz', '+0Hz', '+5Hz'
    - volume: កម្រិតឮ ឧ. '+0%', '+10%'
    """
    voice = KHMER_VOICES.get(voice_key, KHMER_VOICES["female"])
    _norm_txt = normalize_math_and_numbers(text)
    chunks = split_text_chunks(_norm_txt, max_chars=800)

    if not chunks:
        raise ValueError("អត្ថបទមិនអាចទទេបានទេ។")

    audio_buffer = bytearray()

    for chunk in chunks:
        communicate = edge_tts.Communicate(
            text=chunk,
            voice=voice,
            rate=rate,
            pitch=pitch,
            volume=volume,
        )
        async for message in communicate.stream():
            if message["type"] == "audio":
                audio_buffer.extend(message["data"])

    return bytes(audio_buffer)
