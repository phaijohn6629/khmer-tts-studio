"""តេស្តស្លាក [pause: Xs] និងស្ទីលសំឡេង Gemini (offline) — រត់ដោយ: pytest test_pause_tags.py"""
import asyncio
import shutil
from array import array

import pytest

import audio_post
import tts_engine
from providers.gemini import INTERACTIONS_URL, _audio_from_response, _build_request
from text_processor import normalize_keeping_pause_tags, split_pause_tags
from tts_engine import build_speech_plan


@pytest.mark.parametrize(
    "text, expected",
    [
        ("សួស្តី", [("សួស្តី", 0)]),
        ("ក [pause: 0.5s] ខ", [("ក", 500), ("ខ", 0)]),
        ("ក[pause:1.2s]ខ", [("ក", 1200), ("ខ", 0)]),
        ("ក [ PAUSE : .5 s ] ខ", [("ក", 500), ("ខ", 0)]),
        ("ក [pause: ១.៥s] ខ", [("ក", 1500), ("ខ", 0)]),
        ("[pause: 1s] ក", [("", 1000), ("ក", 0)]),
        ("ក [pause: 1s]", [("ក", 1000), ("", 0)]),
        ("ក [pause: 1s][pause: 2s] ខ", [("ក", 1000), ("", 2000), ("ខ", 0)]),
    ],
)
def test_split_pause_tags(text, expected):
    assert split_pause_tags(text) == expected


@pytest.mark.parametrize("text", ["[pause]", "[pause: s]", "[pause: -1s]", "[pause: 1]", "[0, 1]"])
def test_non_tags_are_left_alone(text):
    assert split_pause_tags(text) == [(text, 0)]


def test_pause_limits():
    with pytest.raises(ValueError):
        split_pause_tags("ក [pause: 11s] ខ")
    with pytest.raises(ValueError):
        split_pause_tags("ក [pause: 10s] " * 7)


def test_plan_merges_leading_trailing_and_consecutive_pauses():
    lead, parts = build_speech_plan("[pause: 1s] ក [pause: 1s] [pause: 2s] ខ [pause: 0.5s] ។", "standard")
    assert lead == 1000
    assert [pause for _, pause in parts] == [3000, 500]


def test_plan_keeps_math_normalized_and_tag_unspoken():
    _, parts = build_speech_plan("$x^2$ [pause: 0.5s] $y$", "gemini")
    spoken = [" ".join(text for text, _ in segments) for segments, _ in parts]
    assert spoken == ["អ៊ិច ការ៉េ", "អ៊ីក្រិក"]


def test_preview_keeps_tags():
    assert normalize_keeping_pause_tags("x [pause: 0.5s] y") == "អ៊ិច [pause: 0.5s] អ៊ីក្រិក"


def test_trim_silence_removes_only_padding():
    quiet, tone = [0] * 4800, [5000] * 2400
    pcm = array("h", quiet + tone + quiet).tobytes()
    guard = audio_post.SAMPLE_RATE * audio_post.TRIM_GUARD_MS // 1000
    assert len(audio_post.trim_silence(pcm, True, True)) // 2 == len(tone) + 2 * guard
    assert audio_post.trim_silence(pcm, False, False) == pcm


def test_digital_silence_is_exact():
    assert audio_post.digital_silence(500) == bytes(24000)  # 12000 samples × 2 bytes


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ត្រូវការ FFmpeg")
def test_joined_audio_has_requested_silence():
    async def run():
        tone = array("h", [8000, 8000, -8000, -8000] * 6000).tobytes()  # 1 វិនាទី
        pcm_args = ["-f", "s16le", "-ar", "24000", "-ac", "1"]
        mp3 = await audio_post._ffmpeg_pipe(shutil.which("ffmpeg"), tone, pcm_args, ["-f", "mp3"])
        joined = await audio_post.join_with_silence(0, [(mp3, 1500), (mp3, 0)])
        return await audio_post._ffmpeg_pipe(shutil.which("ffmpeg"), joined, ["-f", "mp3"], pcm_args)

    samples = array("h")
    samples.frombytes(asyncio.run(run()))
    longest = current = 0
    for x in samples:
        current = current + 1 if abs(x) < 160 else 0
        longest = max(longest, current)
    assert 1.45 < longest / 24000 < 1.65  # 1.5s + រឹម 40ms សងខាង


class _FakeProvider:
    def __init__(self):
        self.calls = []

    async def synthesize(self, segments, voice_key, rate, pitch, volume, **options):
        self.calls.append((segments, options))
        return b"mp3"


def test_engine_synthesizes_each_part_and_passes_style(monkeypatch):
    fake, joined = _FakeProvider(), []

    async def fake_join(lead, clips):
        joined.append((lead, clips))
        return b"joined"

    monkeypatch.setattr(tts_engine, "get_provider", lambda name: fake)
    monkeypatch.setattr(tts_engine, "join_with_silence", fake_join)
    audio = asyncio.run(tts_engine.synthesize_khmer_speech(
        "ក [pause: 0.5s] ខ", engine="gemini", style_prompt="calm"
    ))
    assert audio == b"joined"
    assert joined == [(0, [(b"mp3", 500), (b"mp3", 0)])]
    assert [options for _, options in fake.calls] == [{"style_prompt": "calm"}] * 2


def test_engine_without_tags_does_not_reencode(monkeypatch):
    fake = _FakeProvider()
    monkeypatch.setattr(tts_engine, "get_provider", lambda name: fake)
    assert asyncio.run(tts_engine.synthesize_khmer_speech("ក")) == b"mp3"
    assert fake.calls[0][1] == {}


def test_gemini_style_stays_out_of_spoken_text():
    url, payload = _build_request("អ៊ិច ការ៉េ", "speak slowly")
    content = payload["input"][0]["content"][0]
    assert url == INTERACTIONS_URL
    assert content["text"] == "អ៊ិច ការ៉េ"
    assert content["annotations"] == [{"type": "speech_metadata", "style": "speak slowly"}]


def test_gemini_without_style_uses_generate_content():
    url, payload = _build_request("ក", None)
    assert url.endswith(":generateContent")
    assert payload["contents"] == [{"parts": [{"text": "ក"}]}]


@pytest.mark.parametrize(
    "body",
    [
        {"candidates": [{"content": {"parts": [{"inlineData": {"data": "aGk="}}]}}]},
        {"steps": [{"type": "model_output", "content": [{"type": "audio", "data": "aGk="}]}]},
    ],
)
def test_gemini_reads_both_response_shapes(body):
    assert _audio_from_response(body) == b"hi"
