"""ដំណើរការសំឡេងក្រោយបំប្លែង (Studio Warmth) តាម FFmpeg — ស្រេចចិត្ត។
បើគ្មាន FFmpeg ឬមានបញ្ហា នឹងត្រឡប់សំឡេងដើមវិញ ដោយមិនធ្វើឱ្យប្រព័ន្ធគាំង។
សំឡេងនៅក្នុង RAM ទាំងស្រុង (ឆ្លងកាត់ pipe មិនសរសេរឯកសារ)។
"""
import asyncio
import shutil
import sys
from array import array
from typing import List, Tuple

from providers.standard import FRAME_MS, SILENT_FRAME

FFMPEG_TIMEOUT_S = 30
SAMPLE_RATE = 24000
# កម្រិតដែលចាត់ទុកថាស្ងាត់ (PCM 16-bit ≈ -46 dBFS) និងរឹមដែលទុកការពារកុំឱ្យដាច់ពាក្យ
SILENCE_THRESHOLD = 160
TRIM_GUARD_MS = 40

# ច្រវាក់តម្រង Studio Warmth
STUDIO_WARMTH_FILTERS = ",".join(
    [
        "equalizer=f=150:t=q:w=1:g=2",  # កក់ក្តៅបន្តិចនៅ 150Hz
        "equalizer=f=3000:t=q:w=1:g=-2",  # បន្ថយភាពរឹងរអាសនៅ 3kHz
        "acompressor=threshold=-18dB:ratio=2:attack=20:release=250:makeup=1",
        "loudnorm=I=-14:TP=-1.5:LRA=11",  # កម្រិតឮ -14 LUFS
    ]
)


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


async def apply_studio_warmth(audio: bytes) -> bytes:
    """ត្រឡប់ MP3 ដែលបានកែសម្ផស្ស ឬ audio ដើមបើ FFmpeg មិនអាចប្រើបាន។"""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg or not audio:
        return audio
    try:
        proc = await asyncio.create_subprocess_exec(
            ffmpeg, "-hide_banner", "-loglevel", "error",
            "-f", "mp3", "-i", "pipe:0",
            "-af", STUDIO_WARMTH_FILTERS,
            "-ar", "24000", "-ac", "1", "-c:a", "libmp3lame", "-b:a", "64k",
            "-f", "mp3", "pipe:1",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            out, _ = await asyncio.wait_for(proc.communicate(audio), FFMPEG_TIMEOUT_S)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            return audio
        return out if proc.returncode == 0 and out else audio
    except Exception:
        return audio


async def _ffmpeg_pipe(
    ffmpeg: str, data: bytes, input_args: list, output_args: list, timeout: int = FFMPEG_TIMEOUT_S
) -> bytes:
    proc = await asyncio.create_subprocess_exec(
        ffmpeg, "-hide_banner", "-loglevel", "error",
        *input_args, "-i", "pipe:0", *output_args, "pipe:1",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        out, _ = await asyncio.wait_for(proc.communicate(data), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        raise RuntimeError("FFmpeg ប្រើពេលយូរពេក ពេលភ្ជាប់សំឡេង។") from None
    if proc.returncode != 0 or not out:
        raise RuntimeError("FFmpeg ភ្ជាប់សំឡេងមិនបានទេ។")
    return out


def trim_silence(pcm: bytes, start: bool, end: bool) -> bytes:
    """កាត់ភាពស្ងាត់ដែលម៉ាស៊ីន TTS បន្ថែមនៅដើម/ចុង (PCM s16le mono)។"""
    samples = array("h")
    samples.frombytes(pcm[: len(pcm) - len(pcm) % 2])
    if sys.byteorder == "big":
        samples.byteswap()
    guard = SAMPLE_RATE * TRIM_GUARD_MS // 1000
    first, last = 0, len(samples)
    if start:
        loud = next((i for i, x in enumerate(samples) if abs(x) > SILENCE_THRESHOLD), 0)
        first = max(0, loud - guard)
    if end:
        for i in range(len(samples) - 1, -1, -1):
            if abs(samples[i]) > SILENCE_THRESHOLD:
                last = min(len(samples), i + 1 + guard)
                break
    return pcm[first * 2 : last * 2]


def digital_silence(ms: int) -> bytes:
    """ភាពស្ងាត់សុទ្ធ (សូន្យទាំងអស់) ប្រវែង ms ជា PCM s16le mono។"""
    return bytes(SAMPLE_RATE * ms // 1000 * 2)


async def decode_to_pcm(audio: bytes) -> bytes:
    """MP3 ឬ WAV → PCM s16le 24kHz mono (កំណត់ទម្រង់ច្បាស់លាស់ ព្រោះទិន្នន័យមកពីអ្នកប្រើ)"""
    fmt = "wav" if audio[:4] == b"RIFF" else "mp3"
    return await _ffmpeg_pipe(
        shutil.which("ffmpeg"), audio, ["-f", fmt], ["-f", "s16le", "-ar", str(SAMPLE_RATE), "-ac", "1"]
    )


async def encode_mp3(pcm: bytes, bitrate: str = "64k") -> bytes:
    """PCM s16le 24kHz mono → MP3"""
    return await _ffmpeg_pipe(
        shutil.which("ffmpeg"), pcm,
        ["-f", "s16le", "-ar", str(SAMPLE_RATE), "-ac", "1"],
        ["-c:a", "libmp3lame", "-b:a", bitrate, "-f", "mp3"],
        timeout=180,  # មេរៀនវែងត្រូវការពេលយូរ
    )


async def join_with_silence(lead_ms: int, clips: List[Tuple[bytes, int]]) -> bytes:
    """
    ភ្ជាប់ MP3 [(សំឡេង, ភាពស្ងាត់បន្ទាប់ពីវាជា ms)] សម្រាប់ស្លាក [pause: Xs]។
    មាន FFmpeg៖ ឌិកូដជា PCM → កាត់ភាពស្ងាត់ដើម → បញ្ចូលភាពស្ងាត់ប្រវែងជាក់លាក់ → អ៊ិនកូដម្តង។
    គ្មាន FFmpeg៖ ប្រើ frame MP3 ស្ងាត់ (ភាពជាក់លាក់ ±24ms)។
    """
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        output = bytearray(SILENT_FRAME * round(lead_ms / FRAME_MS))
        for audio, pause in clips:
            output.extend(audio)
            output.extend(SILENT_FRAME * round(pause / FRAME_MS))
        return bytes(output)

    pcm = bytearray(digital_silence(lead_ms))
    for index, (audio, pause) in enumerate(clips):
        decoded = await _ffmpeg_pipe(
            ffmpeg, audio, ["-f", "mp3"], ["-f", "s16le", "-ar", str(SAMPLE_RATE), "-ac", "1"]
        )
        pcm.extend(trim_silence(decoded, start=bool(index or lead_ms), end=bool(pause)))
        pcm.extend(digital_silence(pause))
    return await _ffmpeg_pipe(
        ffmpeg, bytes(pcm),
        ["-f", "s16le", "-ar", str(SAMPLE_RATE), "-ac", "1"],
        ["-c:a", "libmp3lame", "-b:a", "48k", "-f", "mp3"],
    )
