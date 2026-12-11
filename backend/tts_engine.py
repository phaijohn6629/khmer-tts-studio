"""ចំណុចចូលតែមួយសម្រាប់ការបំប្លែងអត្ថបទ → សំឡេង។
Pipeline: ស្លាក [pause: Xs] → normalize → ផ្អាកតាមកំណាត់ → provider (standard/google/gemini/voxcpm) → Studio Warmth
"""
import logging
import re
import shutil
from typing import List, Optional, Tuple

from dotenv import load_dotenv

from audio_post import apply_studio_warmth, decode_to_pcm, digital_silence, encode_mp3, join_with_silence, trim_silence, SAMPLE_RATE
from providers import DEFAULT_ENGINE, get_provider
from text_processor import (
    _PAUSE_TAG,
    apply_custom_rules,
    normalize_math_and_numbers,
    split_pause_segments,
    split_pause_tags,
)

load_dotenv()  # អាន backend/.env (API keys)

logger = logging.getLogger("tts_engine")


def ensure_ffmpeg() -> Optional[str]:
    """
    ប្រើ ffmpeg របស់ប្រព័ន្ធបើមាន បើគ្មាន ប្រើ static-ffmpeg (ទាញយកលើកដំបូង)។
    static-ffmpeg ត្រូវបានបន្ថែមទៅ PATH ដូច្នេះ shutil.which("ffmpeg") គ្រប់កន្លែងរកឃើញ។
    ត្រឡប់ទីតាំង ffmpeg ឬ None (មិនធ្វើឱ្យ Server គាំង)។
    """
    path = shutil.which("ffmpeg")
    if path:
        return path
    try:
        import static_ffmpeg

        static_ffmpeg.add_paths()
    except Exception as e:
        logger.warning("រក FFmpeg មិនបាន៖ %s: %s", type(e).__name__, e)
        return None
    return shutil.which("ffmpeg")


ensure_ffmpeg()

DEFAULT_RATE = "-5%"
DEFAULT_PITCH = "-2Hz"
CHUNK_GAP_MS = 450  # ភាពស្ងាត់រវាងកំណាត់ ពេលបញ្ចូលគ្នា


Segments = List[Tuple[str, int]]


def build_speech_plan(
    text: str, engine: str, custom_rules: Optional[List[Tuple[str, str]]] = None
) -> Tuple[int, List[Tuple[Segments, int]]]:
    """
    ត្រឡប់ (ភាពស្ងាត់មុនគេ ms, [(កំណាត់ដែលត្រូវអាន, ភាពស្ងាត់បន្ទាប់ពីស្លាក ms), ...])
    ផ្នែកដែលគ្មានពាក្យអាចអាន ត្រូវបូកភាពស្ងាត់ចូលផ្នែកមុន។
    """
    lead_ms = 0
    parts: List[Tuple[Segments, int]] = []
    for chunk, pause in split_pause_tags(text):
        spoken = normalize_math_and_numbers(apply_custom_rules(chunk, custom_rules), engine)
        segments = split_pause_segments(spoken)
        if segments:
            parts.append((segments, pause))
        elif parts:
            parts[-1] = (parts[-1][0], parts[-1][1] + pause)
        else:
            lead_ms += pause
    return lead_ms, parts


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
    style_prompt: Optional[str] = None,
    custom_rules: Optional[List[Tuple[str, str]]] = None,
    prompt_wav: Optional[bytes] = None,
    prompt_text: Optional[str] = None,
) -> bytes:
    """បំប្លែងអត្ថបទខ្មែរទៅជាសំឡេង MP3 (ជា bytes ក្នុង RAM)។"""
    provider = get_provider(engine)
    lead_ms, parts = build_speech_plan(text, engine, custom_rules)

    if not parts:
        raise ValueError("អត្ថបទមិនអាចទទេបានទេ។")

    options = {}
    if engine == "voxcpm":
        options = {
            "clone_voice_id": clone_voice_id, "cfg_value": cfg_value,
            "voice_style": voice_style, "remote_url": remote_url,
        }
        if prompt_wav:  # សំឡេងគំរូពី Browser
            options.update(prompt_wav=prompt_wav, prompt_text=prompt_text)
    elif engine == "gemini":
        # ការណែនាំស្ទីលបញ្ជូនដាច់ពីអត្ថបទ — មិនឆ្លងកាត់ការ normalize ហើយមិនប៉ះរូបមន្ត
        options = {"style_prompt": style_prompt}

    # ម្តងមួយផ្នែក ដើម្បីកុំលើសកំណត់សំណើរបស់ API
    clips = []
    for segments, pause in parts:
        clip = await provider.synthesize(segments, voice_key, rate, pitch, volume, **options)
        clips.append((clip, pause))

    if not lead_ms and len(clips) == 1 and not clips[0][1]:
        audio = clips[0][0]  # គ្មានស្លាកផ្អាក
    else:
        audio = await join_with_silence(lead_ms, clips)
    return await apply_studio_warmth(audio) if studio else audio


# ===== បញ្ចូលកំណាត់ទាំងអស់ជាឯកសារតែមួយ + ចំណងជើងរង (.srt) =====
async def merge_chunks(clips: List[bytes], texts: List[str]) -> Tuple[bytes, List[Tuple[int, int]]]:
    """
    ភ្ជាប់សំឡេងកំណាត់ៗ ដោយមានភាពស្ងាត់ CHUNK_GAP_MS រវាងវា។
    ត្រឡប់ (PCM s16le mono, [(ពេលចាប់ផ្តើម ms, ពេលចប់ ms) របស់កំណាត់នីមួយៗ])
    """
    pcm = bytearray()
    timings: List[Tuple[int, int]] = []
    to_ms = lambda size: round(size / 2 * 1000 / SAMPLE_RATE)
    for index, (audio, text) in enumerate(zip(clips, texts)):
        if index:
            pcm.extend(digital_silence(CHUNK_GAP_MS))
        tags = list(_PAUSE_TAG.finditer(text))
        # កាត់ភាពស្ងាត់ដែលម៉ាស៊ីន TTS បន្ថែម ប៉ុន្តែរក្សាស្លាក [pause] ដែលអ្នកប្រើដាក់នៅដើម/ចុង
        starts_with_pause = bool(tags) and not text[: tags[0].start()].strip()
        ends_with_pause = bool(tags) and not re.search(r"[^\W_]", text[tags[-1].end() :])
        clip = trim_silence(
            await decode_to_pcm(audio), start=not starts_with_pause, end=not ends_with_pause
        )
        start = to_ms(len(pcm))
        pcm.extend(clip)
        timings.append((start, to_ms(len(pcm))))
    return bytes(pcm), timings


async def merged_mp3(clips: List[bytes], texts: List[str]) -> bytes:
    pcm, _ = await merge_chunks(clips, texts)
    return await encode_mp3(pcm)


def _srt_time(ms: int) -> str:
    seconds, ms = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02},{ms:03}"


def build_srt(texts: List[str], timings: List[Tuple[int, int]]) -> str:
    """បង្កើតឯកសារ .srt — ស្លាក [pause] មិនបង្ហាញ ហើយគ្មានបន្ទាត់ទទេក្នុងប្លុក"""
    blocks = []
    for text, (start, end) in zip(texts, timings):
        lines = [" ".join(line.split()) for line in _PAUSE_TAG.sub(" ", text).splitlines()]
        caption = "\n".join(line for line in lines if line)
        if caption:
            blocks.append(f"{len(blocks) + 1}\n{_srt_time(start)} --> {_srt_time(end)}\n{caption}\n")
    return "\n".join(blocks)
