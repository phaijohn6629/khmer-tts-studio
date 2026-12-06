import asyncio
import math
import re
from typing import Optional, Tuple

import edge_tts
from text_processor import (
    normalize_math_and_numbers,
    split_pause_segments,
    split_text_chunks,
)

# បញ្ជីសំឡេងខ្មែរស្តង់ដារ
KHMER_VOICES = {
    "male": "km-KH-PisethNeural",
    "female": "km-KH-SreymomNeural",
}

# ទម្រង់សំឡេងរបស់ edge-tts៖ MP3 24kHz, 48kbps, mono
FRAME_BYTES = 144
FRAME_MS = 24
BYTES_PER_MS = FRAME_BYTES / FRAME_MS
# frame ស្ងាត់មួយ (header ដូច edge-tts ហើយទិន្នន័យសូន្យទាំងអស់)
SILENT_FRAME = bytes.fromhex("fff364c4") + bytes(FRAME_BYTES - 4)

# ពេលវេលាពាក្យដែល edge-tts រាយការណ៍ មកមុនសំឡេងពិតប្រហែល 115ms
AUDIO_DELAY_MS = 115
# ទុកកន្ទុយសំឡេងបន្ទាប់ពីពាក្យចុងក្រោយ ដើម្បីកុំឱ្យដាច់ពាក្យ (ត្រូវពង្រីកពេលនិយាយយឺត)
TAIL_MARGIN_MS = 220
TAIL_MARGIN_MIN_MS = 150
TAIL_SILENCE_START_MS = 130

# កំណត់ចំនួនសំណើក្នុងពេលតែមួយ (សមស្របសម្រាប់ Render Free Tier)
MAX_CONCURRENT_REQUESTS = 4


async def _synthesize_chunk(
    text: str, **options
) -> Tuple[bytes, Optional[float], Optional[float]]:
    """ត្រឡប់ (សំឡេង, ពេលចាប់ផ្ដើមពាក្យដំបូង, ពេលចប់ពាក្យចុងក្រោយ) គិតជា ms។"""
    communicate = edge_tts.Communicate(text=text, boundary="WordBoundary", **options)
    audio = bytearray()
    first_start = last_end = None
    async for message in communicate.stream():
        if message["type"] == "audio":
            audio.extend(message["data"])
        elif message["type"] == "WordBoundary":
            # ឯកតារបស់ edge-tts គឺ 100 ណាណូវិនាទី
            start = message["offset"] / 10_000
            if first_start is None:
                first_start = start
            last_end = start + message["duration"] / 10_000
    return bytes(audio), first_start, last_end


async def _synthesize_segment(
    text: str, semaphore: asyncio.Semaphore, **options
) -> Tuple[bytes, Optional[float], Optional[float]]:
    """បំប្លែងកំណាត់មួយ (អាចមានច្រើន chunk បើវែងពេក)។"""
    audio = bytearray()
    first_start = last_end = None
    for index, chunk in enumerate(split_text_chunks(text, max_chars=800)):
        async with semaphore:
            data, start, end = await _synthesize_chunk(chunk, **options)
        if index == 0:
            first_start = start
        last_end = None if end is None else len(audio) / BYTES_PER_MS + end
        audio.extend(data)
    return bytes(audio), first_start, last_end


def _rate_scale(rate: str) -> float:
    """មេគុណពេលវេលា៖ និយាយយឺត (-30%) → កន្ទុយសំឡេងវែងជាង។"""
    match = re.fullmatch(r"([+-]\d+)%", rate.strip())
    speed = 1 + int(match.group(1)) / 100 if match else 1.0
    return min(2.0, max(0.5, 1 / max(speed, 0.01)))


def _join_with_pauses(results, pauses, rate: str = "+0%") -> bytes:
    """
    ភ្ជាប់កំណាត់សំឡេងដោយបញ្ចូលភាពស្ងាត់ពិត។
    edge-tts បន្ថែមភាពស្ងាត់ខ្លួនឯងនៅដើម និងចុងកំណាត់នីមួយៗ ដូច្នេះត្រូវកាត់ចុង
    ហើយដកចេញពីរយៈពេលផ្អាក ដើម្បីឱ្យការផ្អាកដែលស្ដាប់ឮ ស្មើនឹងតម្លៃកំណត់។
    """
    scale = _rate_scale(rate)
    margin_ms = max(TAIL_MARGIN_MIN_MS, TAIL_MARGIN_MS * scale)
    silence_start_ms = TAIL_SILENCE_START_MS * scale
    output = bytearray()
    for index, ((audio, _, last_end), pause) in enumerate(zip(results, pauses)):
        if not pause:
            output.extend(audio)
            continue

        tail_ms = 0.0
        if last_end is not None:
            keep = math.ceil((last_end + margin_ms) / FRAME_MS) * FRAME_BYTES
            audio = audio[:keep]
            tail_ms = max(0.0, len(audio) / BYTES_PER_MS - last_end - silence_start_ms)

        next_start = results[index + 1][1]
        lead_ms = 0.0 if next_start is None else next_start + AUDIO_DELAY_MS

        silent_frames = max(0, round((pause - tail_ms - lead_ms) / FRAME_MS))
        output.extend(audio)
        output.extend(SILENT_FRAME * silent_frames)
    return bytes(output)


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
    segments = split_pause_segments(normalize_math_and_numbers(text))

    if not segments:
        raise ValueError("អត្ថបទមិនអាចទទេបានទេ។")

    semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)
    results = await asyncio.gather(
        *(
            _synthesize_segment(
                segment,
                semaphore,
                voice=voice,
                rate=rate,
                pitch=pitch,
                volume=volume,
            )
            for segment, _ in segments
        )
    )

    return _join_with_pauses(results, [pause for _, pause in segments], rate)
