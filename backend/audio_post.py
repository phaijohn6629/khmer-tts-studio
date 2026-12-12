"""ដំណើរការសំឡេងក្រោយបំប្លែង (Studio Warmth) តាម FFmpeg — ស្រេចចិត្ត។
បើគ្មាន FFmpeg ឬមានបញ្ហា នឹងត្រឡប់សំឡេងដើមវិញ ដោយមិនធ្វើឱ្យប្រព័ន្ធគាំង។
សំឡេងនៅក្នុង RAM ទាំងស្រុង (ឆ្លងកាត់ pipe មិនសរសេរឯកសារ)។
"""
import asyncio
import json
import shutil
import sys
from array import array
from typing import List, Optional, Tuple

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


async def encode_mp3(pcm: bytes, bitrate: str = "64k", audio_filter: Optional[str] = None) -> bytes:
    """PCM s16le 24kHz mono → MP3 (audio_filter = ច្រវាក់តម្រង FFmpeg ស្រេចចិត្ត ឧ. loudnorm)"""
    return await _ffmpeg_pipe(
        shutil.which("ffmpeg"), pcm,
        ["-f", "s16le", "-ar", str(SAMPLE_RATE), "-ac", "1"],
        [*(["-af", audio_filter] if audio_filter else []), "-ar", str(SAMPLE_RATE),
         "-c:a", "libmp3lame", "-b:a", bitrate, "-f", "mp3"],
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


# ===== Studio Audio Mastering — Auto-Trim, Loudness -14 LUFS, BGM Mixer =====
LOUDNESS_TARGET = "I=-14:TP=-1.5:LRA=11"  # YouTube / Broadcast
BGM_FADE_S = 2.0  # តន្ត្រីផ្ទៃខាងក្រោយរសាត់បាត់ក្នុង ២ វិនាទីចុងក្រោយ
BGM_DEFAULT_VOLUME_PCT = 12
MASTER_TIMEOUT_S = 180


def is_supported_bgm(data: bytes) -> bool:
    """MP3 (ID3 ឬ frame sync) ឬ WAV (RIFF) ប៉ុណ្ណោះ"""
    return data[:4] == b"RIFF" or data[:3] == b"ID3" or (len(data) > 2 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0)


def _samples(pcm: bytes) -> "array":
    samples = array("h")
    samples.frombytes(pcm[: len(pcm) - len(pcm) % 2])
    if sys.byteorder == "big":
        samples.byteswap()
    return samples


def _to_bytes(samples: "array") -> bytes:
    if sys.byteorder == "big":
        samples = array("h", samples)
        samples.byteswap()
    return samples.tobytes()


async def _ffmpeg_run(ffmpeg: str, args: list, data: bytes, timeout: int = MASTER_TIMEOUT_S) -> Tuple[bytes, str]:
    """ដំណើរការ FFmpeg ដោយ pipe ទាំងស្រុង → (stdout, stderr)"""
    proc = await asyncio.create_subprocess_exec(
        ffmpeg, "-hide_banner", "-nostats", *args,
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    try:
        out, err = await asyncio.wait_for(proc.communicate(data), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        raise RuntimeError("FFmpeg ប្រើពេលយូរពេក ពេលកែសំឡេង។") from None
    if proc.returncode != 0:
        raise RuntimeError("FFmpeg កែសំឡេងមិនបានទេ។")
    return out, err.decode("utf-8", errors="ignore")


_PCM_IN = ["-f", "s16le", "-ar", str(SAMPLE_RATE), "-ac", "1"]


async def loudnorm_filter(ffmpeg: str, pcm: bytes) -> Optional[str]:
    """Loudnorm ពីរជុំ (វាស់ → កែលីនេអ៊ែរ) ដើម្បីបានដល់ -14 LUFS ត្រឹមត្រូវ សូម្បីកំណាត់ខ្លី។
    ត្រឡប់ None បើសំឡេងស្ងាត់ទាំងស្រុង (គ្មានអ្វីត្រូវកែ)។ វាស់មិនបាន → ជុំតែមួយ"""
    single = f"loudnorm={LOUDNESS_TARGET}"
    try:
        _, err = await _ffmpeg_run(
            ffmpeg, ["-loglevel", "info", *_PCM_IN, "-i", "pipe:0",
                     "-af", f"{single}:print_format=json", "-f", "null", "-"], pcm,
        )
        report = json.loads(err[err.rindex("{") : err.rindex("}") + 1])
        measured = {k: float(report[k]) for k in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")}
    except Exception:
        return single
    if measured["input_i"] == float("-inf") or measured["input_i"] < -70:
        return None
    return (
        f"{single}:measured_I={measured['input_i']}:measured_TP={measured['input_tp']}"
        f":measured_LRA={measured['input_lra']}:measured_thresh={measured['input_thresh']}"
        f":offset={measured['target_offset']}:linear=true"
    )


async def master_clip(
    audio: bytes, trim_start: bool = False, trim_end: bool = False, loudnorm: bool = False
) -> bytes:
    """កំណាត់មួយ៖ កាត់ភាពស្ងាត់ដើម/ចុង និង/ឬ កម្រិតឮ -14 LUFS។ មានបញ្ហា/គ្មាន FFmpeg → សំឡេងដើម"""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg or not audio or not (trim_start or trim_end or loudnorm):
        return audio
    try:
        pcm = await decode_to_pcm(audio)
        if trim_start or trim_end:
            pcm = trim_silence(pcm, start=trim_start, end=trim_end) or pcm
        return await encode_mp3(pcm, "64k", await loudnorm_filter(ffmpeg, pcm) if loudnorm else None)
    except Exception:
        return audio


async def mix_bgm(pcm: bytes, bgm: bytes, volume_pct: float, fade_s: float = BGM_FADE_S) -> bytes:
    """លាយតន្ត្រីផ្ទៃខាងក្រោយ (MP3/WAV) ក្រោមសំឡេងនិយាយ៖ លេងវិលជុំបើខ្លី កាត់ឱ្យស្មើប្រវែង
    កម្រិតសំឡេង volume_pct% និងរសាត់បាត់ fade_s វិនាទីចុងក្រោយ។ PCM s16le mono → PCM s16le mono"""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("រកមិនឃើញ FFmpeg នៅលើម៉ាស៊ីន Server ទេ។")
    if not pcm:
        return pcm
    try:
        bgm_pcm = await decode_to_pcm(bgm)
    except RuntimeError:
        raise RuntimeError("មិនអាចអានឯកសារតន្ត្រីផ្ទៃខាងក្រោយបានទេ (សូមប្រើ MP3 ឬ WAV)។") from None
    voice = _samples(pcm)
    music = _samples(bgm_pcm)
    if not len(music):
        raise RuntimeError("ឯកសារតន្ត្រីផ្ទៃខាងក្រោយទទេ។")
    music = (music * (len(voice) // len(music) + 1))[: len(voice)]  # វិលជុំ + កាត់ស្មើសំឡេងនិយាយ

    stereo = array("h", bytes(4 * len(voice)))  # L = សំឡេងនិយាយ, R = តន្ត្រី
    stereo[0::2] = voice
    stereo[1::2] = music

    seconds = len(voice) / SAMPLE_RATE
    fade = min(fade_s, seconds)
    gain = max(0.0, min(100.0, volume_pct)) / 100
    graph = (
        "[0:a]channelsplit=channel_layout=stereo[v][b];"
        f"[b]volume={gain:.4f},afade=t=out:st={seconds - fade:.3f}:d={fade:.3f}[bf];"
        "[v][bf]amerge=inputs=2,pan=mono|c0=c0+c1,alimiter=limit=0.95:level=0[o]"
    )
    out, _ = await _ffmpeg_run(
        ffmpeg, ["-loglevel", "error", "-f", "s16le", "-ar", str(SAMPLE_RATE), "-ac", "2", "-i", "pipe:0",
                 "-filter_complex", graph, "-map", "[o]", *_PCM_IN, "-f", "s16le", "pipe:1"],
        _to_bytes(stereo),
    )
    return out


async def finalize_mp3(
    pcm: bytes, bgm: Optional[bytes] = None, bgm_volume_pct: float = BGM_DEFAULT_VOLUME_PCT, loudnorm: bool = False
) -> bytes:
    """PCM ចុងក្រោយ → MP3៖ (លាយ BGM) → (Loudness -14 LUFS) → អ៊ិនកូដ"""
    if bgm:
        pcm = await mix_bgm(pcm, bgm, bgm_volume_pct)
    filter_chain = None
    if loudnorm and shutil.which("ffmpeg"):
        filter_chain = await loudnorm_filter(shutil.which("ffmpeg"), pcm)
    return await encode_mp3(pcm, "64k", filter_chain)
