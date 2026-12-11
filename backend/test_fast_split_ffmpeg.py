"""តេស្ត Fast Split (វណ្ណយុត្តិខ្មែរ + LaTeX) និងការរក FFmpeg (offline) — រត់ដោយ: pytest test_fast_split_ffmpeg.py"""
import sys
import types

import pytest

import tts_engine
from script_director import fallback_split


# ===== Fast Split =====
@pytest.mark.parametrize("mark", ["។", "៕"])
def test_splits_at_khmer_terminators(mark):
    sentence = "នេះជាប្រយោគសាកល្បងមួយ" + mark
    chunks = fallback_split(" ".join([sentence] * 12), 60)
    assert len(chunks) > 1
    assert all(c.endswith(mark) and len(c) <= 60 for c in chunks), chunks


def test_paragraph_break_always_splits():
    assert fallback_split("កថាខណ្ឌមួយ។\n\nកថាខណ្ឌពីរ៕", 200) == ["កថាខណ្ឌមួយ។", "កថាខណ្ឌពីរ៕"]


def test_long_sentence_does_not_share_a_chunk_with_the_previous_one():
    long_sentence = "ពាក្យ " * 20 + "ចប់។"
    chunks = fallback_split("ខ្លី។ " + long_sentence, 60)
    assert chunks[0] == "ខ្លី។", chunks


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("សួស្តី  ។   លាហើយ ៕", "សួស្តី។ លាហើយ៕"),
        ("ដូចជា ៖ មួយ", "ដូចជា៖ មួយ"),
        ("ផ្សេង ៗ គ្នា​ ។", "ផ្សេងៗ គ្នា។"),
        ("មួយ។ ​  ពីរ។", "មួយ។ ពីរ។"),
        ("ផ្លែឈើ ។ល។", "ផ្លែឈើ ។ល។"),
    ],
)
def test_normalizes_spaces_around_khmer_punctuation(raw, expected):
    assert fallback_split(raw, 200) == [expected]


@pytest.mark.parametrize(
    "formula",
    [
        r"$a  +   b \text{ ។ }$",
        "$$x  =  1 ។\n\n\n\ny ៕ ៖  2$$",
        "$$\n\tf(x)    = x\n$$",
    ],
)
def test_math_blocks_are_preserved_exactly(formula):
    text = f"គណនា   {formula} ។ ចប់៕"
    for max_chars in (10, 40, 200):
        chunks = fallback_split(text, max_chars)
        assert sum(c.count(formula) for c in chunks) == 1, (max_chars, chunks)


# ===== ការរក FFmpeg =====
def _fake_static_ffmpeg(monkeypatch, add_paths):
    monkeypatch.setitem(sys.modules, "static_ffmpeg", types.SimpleNamespace(add_paths=add_paths))


def test_system_ffmpeg_is_preferred(monkeypatch):
    def must_not_run():
        raise AssertionError("មិនត្រូវប្រើ static-ffmpeg ពេលមាន ffmpeg ប្រព័ន្ធ")

    monkeypatch.setattr(tts_engine.shutil, "which", lambda name: "/usr/bin/ffmpeg")
    _fake_static_ffmpeg(monkeypatch, must_not_run)
    assert tts_engine.ensure_ffmpeg() == "/usr/bin/ffmpeg"


def test_falls_back_to_static_ffmpeg(monkeypatch):
    installed = []
    monkeypatch.setattr(tts_engine.shutil, "which", lambda name: "/static/ffmpeg" if installed else None)
    _fake_static_ffmpeg(monkeypatch, lambda: installed.append(True))
    assert tts_engine.ensure_ffmpeg() == "/static/ffmpeg"


def test_failed_download_does_not_crash(monkeypatch):
    def offline():
        raise OSError("គ្មានអ៊ីនធឺណិត")

    monkeypatch.setattr(tts_engine.shutil, "which", lambda name: None)
    _fake_static_ffmpeg(monkeypatch, offline)
    assert tts_engine.ensure_ffmpeg() is None
