"""តេស្ត Fast Split, វចនានុក្រមបញ្ចេញសំឡេង, បញ្ចូលសំឡេង និង .srt (offline) — រត់ដោយ: pytest test_studio_features.py"""
import asyncio
import io
import json
import shutil
import urllib.error
from array import array

import pytest
from fastapi.testclient import TestClient

import audio_post
import script_director
from main import app
from script_director import fallback_split, prepare_script
from text_processor import apply_custom_rules, normalize_keeping_pause_tags
from tts_engine import CHUNK_GAP_MS, build_speech_plan, build_srt, merge_chunks

client = TestClient(app)
needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ត្រូវការ FFmpeg")
RULES = [("log", "ឡូការីត"), ("cos", "កូស៊ីនុស")]


# ===== Fast Split =====
def _no_gemini(*args, **kwargs):
    raise AssertionError("Fast Split មិនត្រូវហៅ Gemini ទេ")


def test_fast_mode_never_calls_gemini_or_rate_limit(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(script_director, "_gemini_chunks", _no_gemini)
    monkeypatch.setattr("main.check_script_rate_limit", _no_gemini)
    res = client.post("/api/script/prepare", json={"text": "សួស្តី។ $x^2$ ។", "mode": "fast"})
    assert res.status_code == 200
    assert res.json()["mode"] == "fast"
    assert "$x^2$" in " ".join(res.json()["chunks"])


def test_unknown_mode_is_rejected():
    assert client.post("/api/script/prepare", json={"text": "ក", "mode": "x"}).status_code == 422


def test_fast_split_never_cuts_a_pause_tag():
    text = "ពាក្យ [pause: 0.5s] " * 40
    for max_chars in range(50, 90):
        chunks = fallback_split(text, max_chars)
        assert sum(c.count("[pause: 0.5s]") for c in chunks) == 40, (max_chars, chunks)


def test_fast_mode_returns_unchanged_text():
    assert prepare_script("សួស្តី។", mode="fast") == {"chunks": ["សួស្តី។"], "mode": "fast"}


# ===== ការកំណត់ការគិតរបស់ Gemini =====
def test_flash_25_disables_thinking():
    assert script_director._thinking_configs("gemini-2.5-flash")[0] == {"thinkingBudget": 0}


def test_rejected_thinking_level_falls_back(monkeypatch):
    sent = []

    def fake_urlopen(request, timeout):
        sent.append(json.loads(request.data)["generationConfig"]["thinkingConfig"])
        if len(sent) == 1:
            raise urllib.error.HTTPError(request.full_url, 400, "unsupported", {}, None)
        return io.BytesIO(b'{"ok": true}')

    monkeypatch.setattr(script_director.urllib.request, "urlopen", fake_urlopen)
    assert script_director._call_gemini("gemini-3-flash", {"generationConfig": {}}, "k") == {"ok": True}
    assert sent == [{"thinkingLevel": "minimal"}, {"thinkingLevel": "low"}]


# ===== វចនានុក្រមបញ្ចេញសំឡេង =====
def test_rules_apply_outside_math_only():
    out = apply_custom_rules(r"log និង $\log x + cos y$ ហើយ cos(x)", RULES)
    assert r"$\log x + cos y$" in out
    assert out.startswith("ឡូការីត និង")
    assert "កូស៊ីនុស (x)" in out


def test_rules_match_whole_latin_words_and_skip_latex_commands():
    text = r"cost arccos blog \log \cos"
    assert apply_custom_rules(text, RULES) == text


def test_rules_ignore_case_prefer_longest_and_do_not_chain():
    rules = [("A", "B"), ("B", "C"), ("គណិត", "ក"), ("គណិតវិទ្យា", "ខ")]
    assert apply_custom_rules("a b គណិតវិទ្យា", rules) == "B C ខ"


def test_currency_does_not_hide_text_from_rules():
    assert "ឡូការីត" in apply_custom_rules("តម្លៃ $5 log តម្លៃ $10", RULES)


def test_rules_never_touch_pause_tags():
    rules = [("pause", "ផ្អាក"), ("s", "អេស")]
    assert normalize_keeping_pause_tags("[pause: 1s]", "standard", rules) == "[pause: 1s]"
    _, parts = build_speech_plan("ក [pause: 1s] ខ", "standard", rules)
    assert [pause for _, pause in parts] == [1000, 0]


def test_rules_reach_normalize_endpoint_and_speech_plan():
    body = {"text": "log", "custom_rules": [{"find": "log", "replace": "ពាក្យថ្មី"}]}
    assert client.post("/api/normalize", json=body).json()["normalized"] == "ពាក្យថ្មី"
    _, parts = build_speech_plan("log", "gemini", [("log", "ពាក្យថ្មី")])
    assert parts[0][0][0][0] == "ពាក្យថ្មី"


# ===== បញ្ចូលសំឡេង និង .srt =====
def test_srt_format():
    srt = build_srt(["ទីមួយ [pause: 1s]\n\nបន្ទាត់ពីរ", "ទីពីរ"], [(0, 1500), (1950, 3_723_004)])
    assert srt == (
        "1\n00:00:00,000 --> 00:00:01,500\nទីមួយ\nបន្ទាត់ពីរ\n\n"
        "2\n00:00:01,950 --> 01:02:03,004\nទីពីរ\n"
    )


def _tone_mp3(seconds: float) -> bytes:
    tone = array("h", [8000, 8000, -8000, -8000] * int(6000 * seconds)).tobytes()
    return asyncio.run(audio_post.encode_mp3(tone))


@needs_ffmpeg
def test_merge_timings_match_audio():
    pcm, timings = asyncio.run(merge_chunks([_tone_mp3(1), _tone_mp3(2)], ["ក", "ខ"]))
    (s1, e1), (s2, e2) = timings
    assert s1 == 0
    assert s2 - e1 == CHUNK_GAP_MS
    assert 950 < e1 - s1 < 1150 and 1950 < e2 - s2 < 2150
    assert abs(len(pcm) / 2 / 24 - e2) <= 1


@needs_ffmpeg
def test_merge_endpoint_returns_mp3_and_srt():
    files = [("files", (f"{i}.mp3", _tone_mp3(1), "audio/mpeg")) for i in range(2)]
    data = {"texts": json.dumps(["ទីមួយ", "ទីពីរ"])}
    mp3 = client.post("/api/audio/merge", files=files, data={**data, "output": "mp3"})
    assert mp3.status_code == 200 and mp3.headers["content-type"] == "audio/mpeg"
    decoded = asyncio.run(audio_post.decode_to_pcm(mp3.content))
    assert 2.3 < len(decoded) / 2 / 24000 < 2.8
    srt = client.post("/api/audio/merge", files=files, data={**data, "output": "srt"})
    assert srt.status_code == 200
    assert "ទីមួយ" in srt.text and "2\n00:00:0" in srt.text


@needs_ffmpeg
def test_merge_rejects_bad_input():
    bad = [("files", ("a.mp3", b"not audio", "audio/mpeg"))]
    assert client.post("/api/audio/merge", files=bad, data={"texts": '["ក"]'}).status_code == 400
    assert client.post("/api/audio/merge", files=bad, data={"texts": "[]"}).status_code == 400
    assert client.post("/api/audio/merge", files=bad, data={"texts": "{"}).status_code == 400
