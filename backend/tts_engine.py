"""ចំណុចចូលតែមួយសម្រាប់ការបំប្លែងអត្ថបទ → សំឡេង។
Pipeline: ស្លាក [pause: Xs] → normalize → ផ្អាកតាមកំណាត់ → provider (standard/google/gemini/voxcpm) → Studio Warmth
"""
import asyncio
import hashlib
import io
import json
import logging
import os
import re
import shutil
import threading
import urllib.error
import zipfile
from collections import OrderedDict
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv

from audio_post import (
    BGM_DEFAULT_VOLUME_PCT,
    BGM_FADE_S,
    SAMPLE_RATE,
    apply_studio_warmth,
    decode_to_pcm,
    digital_silence,
    encode_mp3,
    finalize_mp3,
    join_with_silence,
    master_clip,
    trim_silence,
)
from providers import DEFAULT_ENGINE, get_provider
from text_processor import (
    _PAUSE_TAG,
    apply_custom_rules,
    normalize_keeping_pause_tags,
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


# ===== ព្យាយាមម្តងទៀតស្វ័យប្រវត្តិ (Timeout / GPU Cold Start) =====
MAX_RETRIES = 2            # សរុប 3 ដង (ដំបូង + ព្យាយាមម្តងទៀត 2)
RETRY_BACKOFF_S = 1.5      # រង់ចាំ 1.5s រួច 3s (exponential)
_TRANSIENT_HINTS = re.compile(
    r"timed? ?out|timeout|temporar|unavailable|overload|bad gateway|gateway|connection|reset by peer|"
    r"\b(?:408|425|429|500|502|503|504)\b|ភ្ជាប់|ពេលយូរ",
    re.IGNORECASE,
)


class TTSUpstreamError(RuntimeError):
    """ម៉ាស៊ីនសំឡេងបរាជ័យ ទោះព្យាយាមម្តងទៀតរួច — message ជាខ្មែរ សុវត្ថិភាពសម្រាប់បង្ហាញអ្នកប្រើ"""


def is_transient(error: BaseException) -> bool:
    if isinstance(error, (asyncio.TimeoutError, TimeoutError, ConnectionError, urllib.error.URLError)):
        return True
    if isinstance(error, (ValueError, KeyError)):
        return False
    return isinstance(error, RuntimeError) and bool(_TRANSIENT_HINTS.search(str(error)))


async def _synthesize_with_retry(provider, segments, voice_key, rate, pitch, volume, options) -> bytes:
    for attempt in range(MAX_RETRIES + 1):
        try:
            return await provider.synthesize(segments, voice_key, rate, pitch, volume, **options)
        except Exception as e:
            if not is_transient(e):
                raise
            if attempt == MAX_RETRIES:
                logger.warning("%s បរាជ័យ %d ដង៖ %s", provider.name, attempt + 1, e)
                if provider.name == "voxcpm":
                    msg = "ម៉ាស៊ីន GPU កំពុងចាប់ផ្តើម ឬមិនឆ្លើយតប។ សូមរង់ចាំ ១ នាទី រួចព្យាយាមម្តងទៀត ឬប្តូរទៅម៉ាស៊ីនស្តង់ដារ។"
                else:
                    msg = "ម៉ាស៊ីនសំឡេងមិនឆ្លើយតបទាន់ពេល (បានព្យាយាម 3 ដង)។ សូមព្យាយាមម្តងទៀតបន្តិចក្រោយ។"
                raise TTSUpstreamError(msg) from e
            delay = RETRY_BACKOFF_S * (2 ** attempt)
            logger.info("%s កំហុសបណ្តោះអាសន្ន — ព្យាយាមម្តងទៀតក្រោយ %.1fs៖ %s", provider.name, delay, e)
            await asyncio.sleep(delay)


# ===== Smart Audio Cache (ក្នុង RAM — មិនសរសេរ MP3 ទៅឌីស) =====
CACHE_MAX_BYTES = int(float(os.getenv("AUDIO_CACHE_MAX_MB", "64")) * 1024 * 1024)
_cache: "OrderedDict[str, bytes]" = OrderedDict()
_cache_bytes = 0
_cache_lock = threading.Lock()


def cache_key(
    text: str, engine: str, voice_key: str, rate: str, pitch: str = "", studio: bool = False,
    style_prompt: Optional[str] = None, custom_rules: Optional[List[Tuple[str, str]]] = None,
    clone_voice_id: Optional[str] = None, cfg_value: float = 2.0, voice_style: Optional[str] = None,
    prompt_wav: Optional[bytes] = None, prompt_text: Optional[str] = None,
) -> str:
    """SHA-256 នៃ (text, engine, voice, speed, style_prompt) បូកនឹងប៉ារ៉ាម៉ែត្រផ្សេងដែលប្តូរសំឡេងពិត
    (pitch, studio, វចនានុក្រម, សំឡេងគំរូ, cfg) — ដើម្បីកុំឱ្យ cache ផ្តល់សំឡេងខុស"""
    payload: Dict[str, Any] = {
        "text": text, "engine": engine, "voice": voice_key, "rate": rate, "pitch": pitch,
        "studio": bool(studio), "style_prompt": style_prompt or "",
        "rules": [list(r) for r in (custom_rules or [])],
    }
    if engine == "voxcpm":
        payload.update(
            clone=clone_voice_id or "", cfg=cfg_value, voice_style=voice_style or "",
            ref=hashlib.sha256(prompt_wav).hexdigest() if prompt_wav else "", ref_text=prompt_text or "",
        )
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def cache_get(key: str) -> Optional[bytes]:
    with _cache_lock:
        audio = _cache.get(key)
        if audio is not None:
            _cache.move_to_end(key)
        return audio


def cache_put(key: str, audio: bytes) -> None:
    global _cache_bytes
    if len(audio) > CACHE_MAX_BYTES:
        return
    with _cache_lock:
        _cache_bytes -= len(_cache.pop(key, b""))
        _cache[key] = audio
        _cache_bytes += len(audio)
        while _cache_bytes > CACHE_MAX_BYTES and _cache:
            _cache_bytes -= len(_cache.popitem(last=False)[1])


def cache_clear() -> None:
    global _cache_bytes
    with _cache_lock:
        _cache.clear()
        _cache_bytes = 0


def _key_for(text: str, engine: str, voice_key: str, rate: str, kw: Dict[str, Any]) -> str:
    return cache_key(
        text, engine, voice_key, rate, kw.get("pitch", ""), kw.get("studio", False),
        kw.get("style_prompt"), kw.get("custom_rules"), kw.get("clone_voice_id"),
        kw.get("cfg_value", 2.0), kw.get("voice_style"), kw.get("prompt_wav"), kw.get("prompt_text"),
    )


def is_cached(text: str, engine: str = DEFAULT_ENGINE, voice_key: str = "female", rate: str = "-5%", **kwargs) -> bool:
    """ពិនិត្យថាមាននៅក្នុង cache ឬអត់ (ដើម្បីរំលងការពិនិត្យកូតា/ពិដានចំណាយ)"""
    return cache_get(_key_for(text, engine, voice_key, rate, kwargs)) is not None


async def synthesize_cached(text: str, engine: str = DEFAULT_ENGINE, voice_key: str = "female",
                            rate: str = "-5%", refresh: bool = False, **kwargs) -> Tuple[bytes, bool]:
    """ដូច synthesize_khmer_speech ប៉ុន្តែត្រឡប់ (សំឡេង, មកពី cache?) — cache hit គ្មានការហៅ upstream"""
    key = _key_for(text, engine, voice_key, rate, kwargs)
    hit = None if refresh else cache_get(key)  # refresh = Re-take: រំលង cache
    if hit is not None:
        return hit, True
    audio = await synthesize_khmer_speech(text=text, engine=engine, voice_key=voice_key, rate=rate, **kwargs)
    cache_put(key, audio)
    return audio, False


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
        clip = await _synthesize_with_retry(provider, segments, voice_key, rate, pitch, volume, options)
        clips.append((clip, pause))

    if not lead_ms and len(clips) == 1 and not clips[0][1]:
        audio = clips[0][0]  # គ្មានស្លាកផ្អាក
    else:
        audio = await join_with_silence(lead_ms, clips)
    return await apply_studio_warmth(audio) if studio else audio


def pause_edges(text: str) -> Tuple[bool, bool]:
    """(ស្លាក [pause] នៅដើមអត្ថបទ?, នៅចុងអត្ថបទ?) — ភាពស្ងាត់ទាំងនោះអ្នកប្រើដាក់ដោយចេតនា មិនត្រូវកាត់"""
    tags = list(_PAUSE_TAG.finditer(text))
    starts = bool(tags) and not text[: tags[0].start()].strip()
    ends = bool(tags) and not re.search(r"[^\W_]", text[tags[-1].end() :])
    return starts, ends


async def master_text_clip(audio: bytes, text: str, trim: bool = False, loudnorm: bool = False) -> bytes:
    """Studio Mastering ក្នុងកំណាត់មួយ (កាត់ភាពស្ងាត់លើស + -14 LUFS)។ មិនដំណើរការ cache — cache រក្សាសំឡេងដើម"""
    if not (trim or loudnorm):
        return audio
    starts, ends = pause_edges(text)
    return await master_clip(audio, trim_start=trim and not starts, trim_end=trim and not ends, loudnorm=loudnorm)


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
        # កាត់ភាពស្ងាត់ដែលម៉ាស៊ីន TTS បន្ថែម ប៉ុន្តែរក្សាស្លាក [pause] ដែលអ្នកប្រើដាក់នៅដើម/ចុង
        starts_with_pause, ends_with_pause = pause_edges(text)
        clip = trim_silence(
            await decode_to_pcm(audio), start=not starts_with_pause, end=not ends_with_pause
        )
        start = to_ms(len(pcm))
        pcm.extend(clip)
        timings.append((start, to_ms(len(pcm))))
    return bytes(pcm), timings


async def merged_mp3(
    clips: List[bytes], texts: List[str], bgm: Optional[bytes] = None,
    bgm_volume_pct: float = BGM_DEFAULT_VOLUME_PCT, loudnorm: bool = False,
) -> bytes:
    """MP3 រួម — ស្រេចចិត្តលាយតន្ត្រីផ្ទៃខាងក្រោយ (រសាត់ ២ វិនាទីចុង) និង -14 LUFS"""
    pcm, _ = await merge_chunks(clips, texts)
    if bgm or loudnorm:
        return await finalize_mp3(pcm, bgm, bgm_volume_pct, loudnorm)
    return await encode_mp3(pcm)


def _srt_time(ms: int) -> str:
    seconds, ms = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02},{ms:03}"


def spoken_text_for(
    text: str, engine: Optional[str] = None, custom_rules: Optional[List[Tuple[str, str]]] = None
) -> str:
    """
    អត្ថបទដែលត្រូវអានជាខ្មែរពិតប្រាកដ (LaTeX/លេខ → ពាក្យ) សម្រាប់ការមើលជាមុន និង `spoken_text` ក្នុង manifest។
    ស្លាក [pause] ត្រូវលុប។ .srt/.vtt និង `text` នៅរក្សា LaTeX ដើម មិនប្រើអត្ថបទនេះទេ។
    """
    spoken = normalize_keeping_pause_tags(_PAUSE_TAG.sub(" ", text), engine, custom_rules)
    return "\n".join(line for line in (" ".join(l.split()) for l in spoken.splitlines()) if line)


def build_srt(texts: List[str], timings: List[Tuple[int, int]]) -> str:
    """បង្កើតឯកសារ .srt — ស្លាក [pause] មិនបង្ហាញ ហើយគ្មានបន្ទាត់ទទេក្នុងប្លុក"""
    blocks = []
    for text, (start, end) in zip(texts, timings):
        lines = [" ".join(line.split()) for line in _PAUSE_TAG.sub(" ", text).splitlines()]
        caption = "\n".join(line for line in lines if line)
        if caption:
            blocks.append(f"{len(blocks) + 1}\n{_srt_time(start)} --> {_srt_time(end)}\n{caption}\n")
    return "\n".join(blocks)


# ===== Render Pack (.zip) — សម្រាប់ OpenFilm និង AI Agent =====
async def build_render_pack(
    clips: List[bytes], texts: List[str], meta: Optional[Dict[str, Any]] = None,
    bgm: Optional[bytes] = None, bgm_volume_pct: float = BGM_DEFAULT_VOLUME_PCT, loudnorm: bool = False,
    speakers: Optional[List[Optional[str]]] = None, include_spoken_text: bool = False,
    engine: Optional[str] = None,
) -> bytes:
    """
    កញ្ចប់ .zip៖ chunks/01.mp3… + full_voiceover.mp3 + subtitles.srt + manifest.json
    manifest មានរយៈពេលជា ms ច្បាស់លាស់៖ `file_duration_ms` = ប្រវែងឯកសារ chunks/NN.mp3 ពិត
    ហើយ `start_ms`/`end_ms` = ទីតាំងក្នុង full_voiceover.mp3 (ដូច .srt)។ គ្មានទិន្នន័យ USD ក្នុងនេះទេ។
    """
    to_ms = lambda pcm: round(len(pcm) / 2 * 1000 / SAMPLE_RATE)
    file_ms = [to_ms(await decode_to_pcm(clip)) for clip in clips]
    pcm, timings = await merge_chunks(clips, texts)
    # BGM/-14 LUFS ប៉ះតែ full_voiceover.mp3 — chunks/NN.mp3 នៅតែជាសំឡេងនិយាយសុទ្ធ សម្រាប់ដាក់លើ timeline
    full_mp3 = await finalize_mp3(pcm, bgm, bgm_volume_pct, loudnorm) if (bgm or loudnorm) else await encode_mp3(pcm)
    srt = build_srt(texts, timings)
    width = max(2, len(str(len(clips))))

    entries = []
    for i, (text, (start, end)) in enumerate(zip(texts, timings)):
        entries.append({
            "index": i + 1,
            "file": f"chunks/{str(i + 1).zfill(width)}.mp3",
            "text": _PAUSE_TAG.sub(" ", text).strip(),
            "file_duration_ms": file_ms[i],
            "start_ms": start,
            "end_ms": end,
            "duration_ms": end - start,
            **({"speaker": speakers[i]} if speakers else {}),
            # ស្រេចចិត្ត៖ `text` នៅជា LaTeX ដើម; `spoken_text` ជាអត្ថបទខ្មែរដែលបានអានពិត
            **({"spoken_text": spoken_text_for(text, engine)} if include_spoken_text else {}),
        })
    manifest = {
        "version": 1,
        "format": "khmer-tts-render-pack",
        "chunk_gap_ms": CHUNK_GAP_MS,
        "total_duration_ms": to_ms(pcm),
        "chunk_count": len(clips),
        "full_audio": "full_voiceover.mp3",
        "subtitles": "subtitles.srt",
        "mastering": {"loudness_lufs": -14 if loudnorm else None},
        "bgm": {"volume_pct": bgm_volume_pct, "fade_out_s": BGM_FADE_S} if bgm else None,
        "chunks": entries,
        **(meta or {}),
    }

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:  # MP3 បានបង្ហាប់រួចហើយ
        for entry, clip in zip(entries, clips):
            z.writestr(entry["file"], clip)
        z.writestr("full_voiceover.mp3", full_mp3)
        z.writestr("subtitles.srt", srt)
        z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    return buf.getvalue()
