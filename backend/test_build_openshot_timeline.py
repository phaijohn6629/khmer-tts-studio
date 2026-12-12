"""Tests for scripts/build_openshot_timeline.py (incl. Step 4 duration verification)."""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "build_openshot_timeline.py"
spec = importlib.util.spec_from_file_location("build_openshot_timeline", SCRIPT)
bot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bot)

DURS = [1234, 2001, 999, 3500]


def make_pack(tmp_path, durs=DURS, srt=True, create_files=True):
    pack = tmp_path / "pack"
    (pack / "chunks").mkdir(parents=True)
    chunks = []
    for i, d in enumerate(durs, 1):
        name = f"chunks/{i:02d}.mp3"
        if create_files:
            (pack / name).write_bytes(b"ID3")
        chunks.append({"index": i, "file": name, "file_duration_ms": d})
    (pack / "manifest.json").write_text(json.dumps({"chunks": chunks}))
    if srt:
        (pack / "subtitles.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nhi\n")
    return pack


def test_builds_contiguous_timeline(tmp_path):
    pack = make_pack(tmp_path)
    out = tmp_path / "out" / "p.osp"
    assert bot.main([str(pack), str(out)]) == 0
    proj = json.loads(out.read_text())
    clips = sorted(proj["clips"], key=lambda c: c["position"])
    assert len(clips) == 4 and len(proj["layers"]) == 1
    assert {c["layer"] for c in clips} == {1}
    pos = 0
    for clip, d in zip(clips, DURS):
        assert clip["position"] * 1000 == pytest.approx(pos, abs=0.001)
        assert (clip["end"] - clip["start"]) * 1000 == pytest.approx(d, abs=0.001)
        pos += d
    assert proj["duration"] * 1000 == pytest.approx(sum(DURS), abs=0.001)
    assert proj["khmer_tts"]["subtitles"].endswith("subtitles.srt")


def test_no_subtitles_ok(tmp_path):
    pack = make_pack(tmp_path, srt=False)
    out = tmp_path / "p.osp"
    assert bot.main([str(pack), str(out)]) == 0
    assert json.loads(out.read_text())["khmer_tts"]["subtitles"] is None


def test_verify_returns_total(tmp_path):
    pack = make_pack(tmp_path)
    chunks = bot.load_manifest(pack)
    out = tmp_path / "p.osp"
    out.write_text(json.dumps(bot.build_project(pack, chunks)))
    assert bot.verify_project(out, chunks) == sum(DURS)


def _built(tmp_path):
    pack = make_pack(tmp_path)
    chunks = bot.load_manifest(pack)
    proj = bot.build_project(pack, chunks)
    return pack, chunks, proj


def _verify(tmp_path, proj, chunks):
    out = tmp_path / "bad.osp"
    out.write_text(json.dumps(proj))
    return bot.verify_project(out, chunks)


def test_verify_detects_gap(tmp_path):
    _, chunks, proj = _built(tmp_path)
    proj["clips"][2]["position"] += 0.010
    with pytest.raises(bot.VerifyError, match="gap"):
        _verify(tmp_path, proj, chunks)


def test_verify_detects_overlap(tmp_path):
    _, chunks, proj = _built(tmp_path)
    proj["clips"][1]["position"] -= 0.010
    with pytest.raises(bot.VerifyError, match="overlap"):
        _verify(tmp_path, proj, chunks)


def test_verify_detects_total_mismatch(tmp_path):
    _, chunks, proj = _built(tmp_path)
    proj["clips"][-1]["end"] += 0.005  # last clip 5 ms too long
    with pytest.raises(bot.VerifyError, match="manifest sums"):
        _verify(tmp_path, proj, chunks)


def test_verify_allows_1ms_rounding(tmp_path):
    _, chunks, proj = _built(tmp_path)
    proj["clips"][-1]["end"] += 0.0009
    assert _verify(tmp_path, proj, chunks) == pytest.approx(sum(DURS), abs=1)


def test_verify_detects_clip_count_mismatch(tmp_path):
    _, chunks, proj = _built(tmp_path)
    proj["clips"].pop()
    with pytest.raises(bot.VerifyError, match="clip count"):
        _verify(tmp_path, proj, chunks)


def test_missing_audio_file_fails_verification(tmp_path):
    pack = make_pack(tmp_path, create_files=False)
    assert bot.main([str(pack), str(tmp_path / "p.osp")]) == 1


@pytest.mark.parametrize("bad", [0, -5, None, "x", True])
def test_bad_duration_rejected(tmp_path, bad):
    pack = make_pack(tmp_path)
    (pack / "manifest.json").write_text(json.dumps({"chunks": [{"file": "chunks/01.mp3", "file_duration_ms": bad}]}))
    assert bot.main([str(pack), str(tmp_path / "p.osp")]) == 2


def test_missing_manifest_and_dir(tmp_path):
    assert bot.main([str(tmp_path), str(tmp_path / "p.osp")]) == 2
    assert bot.main([str(tmp_path / "nope"), str(tmp_path / "p.osp")]) == 2


def test_cli_exit_codes(tmp_path):
    pack = make_pack(tmp_path)
    ok = subprocess.run([sys.executable, str(SCRIPT), str(pack), str(tmp_path / "p.osp")], capture_output=True, text=True)
    assert ok.returncode == 0 and "OK" in ok.stdout
    bad = subprocess.run([sys.executable, str(SCRIPT), str(tmp_path / "nope"), str(tmp_path / "q.osp")], capture_output=True, text=True)
    assert bad.returncode == 2 and "error" in bad.stderr
