"""តេស្ត Step 1.6៖ Smart Normalizer, Multi-Speaker Dialogue, Studio Mastering + BGM (offline) — pytest test_step16.py"""
import asyncio
import io
import json
import math
import shutil
import subprocess
import zipfile
from array import array

import pytest
from fastapi.testclient import TestClient

import audio_post
import tts_engine
from khmer_normalizer import auto_normalize
from main import app
from script_director import detect_speakers, fallback_split, parse_dialogue, prepare_script, strip_speaker_tags

client = TestClient(app)
needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ត្រូវការ FFmpeg")


# ===== 1. Smart Khmer Normalizer =====
@pytest.mark.parametrize(
    "text, expected",
    [
        ("ថ្លៃ $14.50", "ថ្លៃ ដប់បួន ដុល្លារ ហាសិប សេន"),
        ("ថ្លៃ $5។", "ថ្លៃ ប្រាំ ដុល្លារ។"),
        ("$1,200", "មួយពាន់ ពីររយ ដុល្លារ"),
        ("75%", "ចិតសិបប្រាំ ភាគរយ"),
        ("12.5%", "ដប់ពីរ ក្បៀស ប្រាំ ភាគរយ"),
        ("60 km/h", "ហុកសិប គីឡូម៉ែត្រក្នុងមួយម៉ោង"),
        ("2.5kg", "ពីរ ក្បៀស ប្រាំ គីឡូក្រាម"),
        ("150 cm", "មួយរយហាសិប សង់ទីម៉ែត្រ"),
        ("ក្នុង km/h", "ក្នុង គីឡូម៉ែត្រក្នុងមួយម៉ោង"),
        ("12/12/2026", "ថ្ងៃទី ដប់ពីរ ខែធ្នូ ឆ្នាំពីរពាន់ ម្ភៃប្រាំមួយ"),
        ("ថ្ងៃទី 5/3/2026", "ថ្ងៃទី ប្រាំ ខែមីនា ឆ្នាំពីរពាន់ ម្ភៃប្រាំមួយ"),  # មិនឱ្យ "ថ្ងៃទី" ពីរដង
        ("2026-03-05", "ថ្ងៃទី ប្រាំ ខែមីនា ឆ្នាំពីរពាន់ ម្ភៃប្រាំមួយ"),
        ("មាន 25 នាក់", "មាន ម្ភៃប្រាំ នាក់"),
        ("៨០ នាក់", "ប៉ែតសិប នាក់"),
        ("5000៛", "ប្រាំពាន់ រៀល"),
        ("012345", "សូន្យ មួយ ពីរ បី បួន ប្រាំ"),  # លេខចាប់ផ្តើមដោយ 0 អានម្តងមួយខ្ទង់
        ("3.14", "បី ក្បៀស ដប់បួន"),
    ],
)
def test_normalizer_converts(text, expected):
    assert auto_normalize(text) == expected


@pytest.mark.parametrize("text", ["H2O", "v1.2 x2", "1,2,3", "31/02/2026", "29/02/2025"])
def test_normalizer_leaves_ambiguous_tokens(text):
    out = auto_normalize(text)
    if text in ("31/02/2026", "29/02/2025"):
        assert "ខែ" not in out  # កាលបរិច្ឆេទមិនពិត មិនត្រូវបំប្លែងជាកាលបរិច្ឆេទ
    else:
        assert out == text


def test_normalizer_preserves_math_pause_and_speaker_tags():
    text = (
        "[គ្រូ]: ដោះស្រាយ $x^2 + 3 = 7$ ជាមួយ 5 ផ្លែ [pause: 1.5s] ចប់ 20 នាក់\n"
        "$$\\frac{1}{2} = 0.5 + 75\\%$$\n"
        "[Speaker A]: ថ្លៃ $14.50"
    )
    out = auto_normalize(text)
    for kept in ("[គ្រូ]:", "$x^2 + 3 = 7$", "[pause: 1.5s]", "$$\\frac{1}{2} = 0.5 + 75\\%$$", "[Speaker A]:"):
        assert kept in out
    assert "ប្រាំ ផ្លែ" in out and "ម្ភៃ នាក់" in out and "ដប់បួន ដុល្លារ ហាសិប សេន" in out
    assert "20" not in out.replace("$x^2 + 3 = 7$", "")


def test_normalizer_math_currency_ambiguity_and_idempotence():
    assert auto_normalize("$5 + 3 = 8$ និង $5") == "$5 + 3 = 8$ និង ប្រាំ ដុល្លារ"
    once = auto_normalize("ថ្ងៃទី 12/12/2026 ថ្លៃ $3.5 បញ្ចុះ 20% ល្បឿន 60 km/h")
    assert auto_normalize(once) == once


def test_normalizer_keeps_newlines():
    assert auto_normalize("មួយ 1\n\nពីរ 2") == "មួយ មួយ\n\nពីរ ពីរ"


def test_normalize_auto_endpoint():
    res = client.post("/api/normalize/auto", json={"text": "ថ្លៃ $14.50 [pause: 1s]"})
    assert res.status_code == 200
    body = res.json()
    assert body["normalized"] == "ថ្លៃ ដប់បួន ដុល្លារ ហាសិប សេន [pause: 1s]" and body["changed"] is True
    same = client.post("/api/normalize/auto", json={"text": "សួស្តី"}).json()
    assert same == {"normalized": "សួស្តី", "changed": False}
    assert client.post("/api/normalize/auto", json={"text": "x" * 20001}).status_code == 422


# ===== 2. Multi-Speaker Dialogue =====
SCRIPT = (
    "សេចក្តីផ្តើម។\n[គ្រូ]: សួស្តី $[a]: x$ ថ្ងៃនេះ។ យើងរៀន [pause: 1s]\nបន្ត\n"
    "[សិស្ស]: បាទ!\n[pause: 1s]\n[Speaker A]:   ល្អ\n[គ្រូ]: ចប់។"
)


def test_detect_speakers_in_order_without_pause_tags_or_math():
    assert detect_speakers(SCRIPT) == ["គ្រូ", "សិស្ស", "Speaker A"]
    assert detect_speakers("[pause: 1s]\nគ្មានអ្នកនិយាយ $$\n[a]: x\n$$") == []


def test_parse_dialogue_continues_speaker_until_next_tag():
    turns = parse_dialogue(SCRIPT)
    assert turns[0] == (None, "សេចក្តីផ្តើម។")
    assert turns[1][0] == "គ្រូ" and "បន្ត" in turns[1][1] and "$[a]: x$" in turns[1][1]
    assert [t[0] for t in turns] == [None, "គ្រូ", "សិស្ស", "Speaker A", "គ្រូ"]


def test_prepare_script_dialogue_returns_parallel_speakers():
    for mode in ("fast", "ai"):  # ក្នុងវេនបំបែកតាមច្បាប់ ទោះ AI ក៏ដោយ
        result = prepare_script(SCRIPT, mode=mode)
        assert result["mode"] == "dialogue"
        assert len(result["chunks"]) == len(result["speakers"])
        assert result["speaker_names"] == ["គ្រូ", "សិស្ស", "Speaker A"]
        assert not any("[គ្រូ]" in c or "[សិស្ស]" in c for c in result["chunks"])
        assert "បាទ! [pause: 1s]" in result["chunks"]


def test_prepare_script_without_speakers_is_unchanged():
    text = "សួស្តី។ ថ្ងៃនេះយើងរៀន [pause: 1s] ជាមួយគ្នា។"
    result = prepare_script(text, mode="fast")
    assert result == {"chunks": fallback_split(text), "mode": "fast"}


def test_strip_speaker_tags():
    assert strip_speaker_tags("[គ្រូ]: សួស្តី\n[សិស្ស]: បាទ") == "សួស្តី\nបាទ"
    assert strip_speaker_tags("[pause: 1s] សួស្តី") == "[pause: 1s] សួស្តី"


def test_script_prepare_endpoint_returns_speakers():
    res = client.post("/api/script/prepare", json={"text": SCRIPT, "mode": "fast"})
    assert res.status_code == 200
    data = res.json()
    assert data["mode"] == "dialogue" and data["speakers"][1] == "គ្រូ"


# ===== 3. Studio Mastering + BGM =====
def pcm_sine(seconds, amp=0.5, freq=440):
    n = int(seconds * audio_post.SAMPLE_RATE)
    return array("h", (int(amp * 32767 * math.sin(2 * math.pi * freq * i / audio_post.SAMPLE_RATE)) for i in range(n)))


def run(coro):
    return asyncio.run(coro)


def to_mp3(samples: array) -> bytes:
    return run(audio_post.encode_mp3(samples.tobytes()))


def decode(mp3: bytes) -> array:
    out = array("h")
    out.frombytes(run(audio_post.decode_to_pcm(mp3)))
    return out


def seconds_of(samples: array) -> float:
    return len(samples) / audio_post.SAMPLE_RATE


def lufs(mp3: bytes) -> float:
    _, err = run(audio_post._ffmpeg_run(
        shutil.which("ffmpeg"),
        ["-loglevel", "info", "-f", "mp3", "-i", "pipe:0", "-af", "loudnorm=print_format=json", "-f", "null", "-"], mp3,
    ))
    return float(json.loads(err[err.rindex("{") : err.rindex("}") + 1])["input_i"])


def padded_clip(lead=1.0, tone=1.0, tail=1.0, amp=0.1) -> bytes:
    samples = array("h", bytes(2 * int(lead * audio_post.SAMPLE_RATE)))
    samples.extend(pcm_sine(tone, amp))
    samples.extend(array("h", bytes(2 * int(tail * audio_post.SAMPLE_RATE))))
    return to_mp3(samples)


@needs_ffmpeg
def test_auto_trim_removes_excess_silence():
    clip = padded_clip()
    trimmed = run(tts_engine.master_text_clip(clip, "សួស្តី", trim=True))
    before, after = seconds_of(decode(clip)), seconds_of(decode(trimmed))
    assert before > 2.9 and 0.95 < after < 1.3


@needs_ffmpeg
def test_auto_trim_keeps_user_pause_tags_at_edges():
    clip = padded_clip()
    start_kept = run(tts_engine.master_text_clip(clip, "[pause: 1s] សួស្តី", trim=True))
    end_kept = run(tts_engine.master_text_clip(clip, "សួស្តី [pause: 1s]", trim=True))
    both = run(tts_engine.master_text_clip(clip, "[pause: 1s] សួស្តី [pause: 1s]", trim=True))
    assert 1.9 < seconds_of(decode(start_kept)) < 2.4
    assert 1.9 < seconds_of(decode(end_kept)) < 2.4
    assert seconds_of(decode(both)) > 2.9


@needs_ffmpeg
def test_loudness_normalizes_quiet_and_loud_chunks_to_the_same_level():
    quiet = to_mp3(pcm_sine(3, amp=0.02))
    loud = to_mp3(pcm_sine(3, amp=0.7))
    levels = [lufs(run(tts_engine.master_text_clip(c, "សួស្តី", loudnorm=True))) for c in (quiet, loud)]
    assert all(abs(level - (-14)) < 1.5 for level in levels), levels
    assert abs(levels[0] - levels[1]) < 1.0


@needs_ffmpeg
def test_mastering_is_noop_when_disabled_or_input_is_garbage():
    clip = padded_clip()
    assert run(tts_engine.master_text_clip(clip, "សួស្តី")) is clip
    assert run(tts_engine.master_text_clip(b"not audio", "សួស្តី", trim=True, loudnorm=True)) == b"not audio"


@needs_ffmpeg
def test_loudnorm_skips_silent_audio():
    silent = to_mp3(array("h", bytes(2 * audio_post.SAMPLE_RATE)))
    assert run(audio_post.loudnorm_filter(shutil.which("ffmpeg"), decode(silent).tobytes())) is None
    assert run(tts_engine.master_text_clip(silent, "x", loudnorm=True))  # មិន crash


@needs_ffmpeg
def test_bgm_volume_loop_and_two_second_fade_out():
    voice = array("h", bytes(2 * 6 * audio_post.SAMPLE_RATE))  # សំឡេងនិយាយស្ងាត់ ៦ វិនាទី → វាស់តែ BGM
    bgm = to_mp3(pcm_sine(2, amp=0.5))  # ខ្លីជាង → ត្រូវវិលជុំ
    mixed = array("h")
    mixed.frombytes(run(audio_post.mix_bgm(voice.tobytes(), bgm, 12)))
    assert len(mixed) == len(voice)

    def peak(a, b):
        return max(abs(x) for x in mixed[int(a * audio_post.SAMPLE_RATE) : int(b * audio_post.SAMPLE_RATE)])

    expected = 0.5 * 32767 * 0.12
    assert expected * 0.7 < peak(0.5, 1.5) < expected * 1.3  # កម្រិត ១២%
    assert peak(2.5, 3.5) > expected * 0.7  # នៅតែលេង (បានវិលជុំ)
    assert peak(3.0, 4.0) > expected * 0.7  # មិនទាន់ចាប់ផ្តើមរសាត់
    assert peak(5.9, 6.0) < expected * 0.15  # រសាត់ស្ទើរស្ងាត់នៅចុង
    assert peak(4.0, 4.5) > peak(5.5, 5.8)  # រសាត់ចុះបន្តិចម្តងៗ


@needs_ffmpeg
def test_bgm_mix_keeps_voice_audible_and_unclipped():
    voice = pcm_sine(3, amp=0.9, freq=300)
    mixed = array("h")
    mixed.frombytes(run(audio_post.mix_bgm(voice.tobytes(), to_mp3(pcm_sine(3, amp=0.9, freq=900)), 100)))
    assert max(abs(x) for x in mixed) <= 0.97 * 32767
    assert max(abs(x) for x in mixed) > 0.5 * 32767


@needs_ffmpeg
def test_bgm_rejects_unreadable_audio():
    with pytest.raises(RuntimeError):
        run(audio_post.mix_bgm(pcm_sine(1).tobytes(), b"ID3" + b"\x00" * 50, 12))


def test_supported_bgm_signatures():
    assert audio_post.is_supported_bgm(b"RIFF....WAVE")
    assert audio_post.is_supported_bgm(b"ID3\x03\x00")
    assert audio_post.is_supported_bgm(b"\xff\xfb\x90\x00")
    assert not audio_post.is_supported_bgm(b"OggS....")
    assert not audio_post.is_supported_bgm(b"")


def merge_form(extra=None, n=2):
    files = [("files", (f"c{i}.mp3", padded_clip(0.3, 0.6, 0.3), "audio/mpeg")) for i in range(n)]
    data = {"texts": json.dumps(["មួយ", "ពីរ"][:n], ensure_ascii=False), **(extra or {})}
    return files, data


@needs_ffmpeg
def test_merge_endpoint_mixes_bgm_with_fade_and_length_unchanged():
    files, data = merge_form()
    plain = client.post("/api/audio/merge", files=files, data=data)
    files, data = merge_form({"bgm_volume": "50", "normalize_loudness": "true"})
    bgm = to_mp3(pcm_sine(5, amp=0.5, freq=700))
    res = client.post("/api/audio/merge", files=[*files, ("bgm", ("music.mp3", bgm, "audio/mpeg"))], data=data)
    assert plain.status_code == res.status_code == 200
    mixed, base = decode(res.content), decode(plain.content)
    assert abs(len(mixed) - len(base)) < audio_post.SAMPLE_RATE * 0.1
    assert abs(lufs(res.content) - (-14)) < 2.0


@needs_ffmpeg
def test_merge_endpoint_rejects_bad_bgm():
    files, data = merge_form()
    res = client.post("/api/audio/merge", files=[*files, ("bgm", ("m.ogg", b"OggS" + b"\0" * 64, "audio/ogg"))], data=data)
    assert res.status_code == 400 and "MP3" in res.json()["detail"]
    res = client.post("/api/audio/merge", files=[*files, ("bgm", ("m.mp3", b"ID3" + b"\0" * 64, "audio/mpeg"))], data=data)
    assert res.status_code == 400
    files, data = merge_form({"bgm_volume": "150"})
    assert client.post("/api/audio/merge", files=files, data=data).status_code == 422


@needs_ffmpeg
def test_zip_pack_with_bgm_keeps_chunks_pure_and_records_it_in_manifest():
    files, data = merge_form({"bgm_volume": "12", "normalize_loudness": "true"})
    bgm = to_mp3(pcm_sine(3, amp=0.5, freq=700))
    res = client.post("/api/tts/batch/zip", files=[*files, ("bgm", ("m.mp3", bgm, "audio/mpeg"))], data=data)
    assert res.status_code == 200
    pack = zipfile.ZipFile(io.BytesIO(res.content))
    manifest = json.loads(pack.read("manifest.json"))
    assert manifest["bgm"] == {"volume_pct": 12.0, "fade_out_s": 2.0}
    assert manifest["mastering"] == {"loudness_lufs": -14}
    assert abs(lufs(pack.read("full_voiceover.mp3")) - (-14)) < 2.0
    # chunks/NN.mp3 នៅតែសំឡេងដើម (សម្រាប់ timeline)
    originals = [f[1][1] for f in files]
    assert [pack.read(e["file"]) for e in manifest["chunks"]] == originals

    plain = client.post("/api/tts/batch/zip", files=files, data={"texts": data["texts"]})
    assert json.loads(zipfile.ZipFile(io.BytesIO(plain.content)).read("manifest.json"))["bgm"] is None


@needs_ffmpeg
def test_tts_endpoint_applies_mastering_flags_after_cache(monkeypatch):
    raw = padded_clip()

    class Provider:
        name = "standard"
        calls = 0

        def is_configured(self):
            return True

        async def synthesize(self, segments, voice_key, rate, pitch, volume="+0%", **options):
            Provider.calls += 1
            return raw

    monkeypatch.setattr(tts_engine, "get_provider", lambda engine: Provider())
    tts_engine.cache_clear()
    body = {"text": "សួស្តីពិភពលោក", "studio": False}
    untouched = client.post("/api/tts", json=body)
    trimmed = client.post("/api/tts", json={**body, "trim_silence": True, "normalize_loudness": True})
    assert untouched.content == raw
    assert trimmed.headers["X-Cache"] == "HIT" and Provider.calls == 1  # មិនបង់ថ្លៃម្តងទៀត
    assert seconds_of(decode(trimmed.content)) < seconds_of(decode(raw)) - 1.5
    assert abs(lufs(trimmed.content) - (-14)) < 2.0
    tts_engine.cache_clear()


def test_batch_chunks_strip_speaker_tags_before_synthesis():
    import main

    req = main.BatchRequest(chunks=["[គ្រូ]: សួស្តី", "[pause: 1s] ល្អ"])
    assert main._batch_texts(req) == ["សួស្តី", "[pause: 1s] ល្អ"]
    script = main.BatchRequest(script="[គ្រូ]: សួស្តី។\n[សិស្ស]: បាទ។")
    assert all("[" not in t for t in main._batch_texts(script))
