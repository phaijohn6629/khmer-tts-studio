"""ដំណើរការសំឡេងក្រោយបំប្លែង (Studio Warmth) តាម FFmpeg — ស្រេចចិត្ត។
បើគ្មាន FFmpeg ឬមានបញ្ហា នឹងត្រឡប់សំឡេងដើមវិញ ដោយមិនធ្វើឱ្យប្រព័ន្ធគាំង។
សំឡេងនៅក្នុង RAM ទាំងស្រុង (ឆ្លងកាត់ pipe មិនសរសេរឯកសារ)។
"""
import asyncio
import shutil

FFMPEG_TIMEOUT_S = 30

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
