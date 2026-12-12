"""Tests for scripts/build_openfilm_timeline.py (incl. Step 4 verification)."""
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "build_openfilm_timeline.py"
spec = importlib.util.spec_from_file_location("build_openfilm_timeline", SCRIPT)
bof = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bof)

DURS = [1234, 2001, 999, 3500]


def make_pack(tmp_path, durs=DURS, srt=True, create_files=True):
    pack = tmp_path / "pack"
    (pack / "chunks").mkdir(parents=True)
    chunks = []
    for i, d in enumerate(durs, 1):
        name = f"chunks/{i:02d}.mp3"
        if create_files:
            (pack / name).write_bytes(b"ID3")
        chunks.append({"index": i, "file": name, "text": f'សួស្តី "{i}" <b>', "file_duration_ms": d})
    (pack / "manifest.json").write_text(json.dumps({"chunks": chunks}))
    if srt:
        (pack / "subtitles.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nhi\n")
    return pack


def built(tmp_path):
    pack = make_pack(tmp_path)
    proj = tmp_path / "film_proj"
    assert bof.main([str(pack), str(proj)]) == 0
    return pack, proj, bof.load_manifest(pack)


def edit_film(proj, old, new):
    f = proj / "film.html"
    s = f.read_text(encoding="utf-8")
    assert old in s
    f.write_text(s.replace(old, new, 1), encoding="utf-8")


def test_builds_skeleton_and_contiguous_clips(tmp_path):
    _, proj, _ = built(tmp_path)
    doc = (proj / "film.html").read_text(encoding="utf-8")
    assert doc.startswith("<!DOCTYPE html>") and 'id="khmer-tts-narration"' in doc
    starts = [int(x) for x in re.findall(r'data-start-ms="(\d+)"', doc)]
    durs = [int(x) for x in re.findall(r'data-duration-ms="(\d+)"', doc)]
    assert durs == DURS and starts == [0, 1234, 3235, 4234]
    assert 'data-total-ms="%d"' % sum(DURS) in doc
    assert doc.count('class="shot"') == 4 and 'data-status="placeholder"' in doc
    assert 'src="audio/subtitles.srt"' in doc
    assert "&lt;b&gt;" in doc and "&quot;1&quot;" in doc  # caption escaped


def test_assets_copied(tmp_path):
    _, proj, _ = built(tmp_path)
    for n in ("01.mp3", "02.mp3", "03.mp3", "04.mp3", "subtitles.srt"):
        assert (proj / "audio" / n).is_file()


def test_no_subtitles_ok(tmp_path):
    pack = make_pack(tmp_path, srt=False)
    proj = tmp_path / "p"
    assert bof.main([str(pack), str(proj)]) == 0
    assert "subtitles.srt" not in (proj / "film.html").read_text(encoding="utf-8")


def test_existing_film_preserved_and_rerun_replaces_section(tmp_path):
    pack = make_pack(tmp_path)
    proj = tmp_path / "p"
    proj.mkdir()
    (proj / "film.html").write_text('<html><body><main id="film"><h1>Mine</h1></main></body></html>')
    assert bof.main([str(pack), str(proj)]) == 0
    assert bof.main([str(pack), str(proj)]) == 0
    doc = (proj / "film.html").read_text(encoding="utf-8")
    assert "<h1>Mine</h1>" in doc and doc.count('id="khmer-tts-narration"') == 1
    assert doc.count("<audio") == 4


def test_verify_returns_total(tmp_path):
    _, proj, chunks = built(tmp_path)
    assert bof.verify_film(proj, chunks) == sum(DURS)


def test_verify_detects_gap(tmp_path):
    _, proj, chunks = built(tmp_path)
    edit_film(proj, 'data-start="3.235"', 'data-start="3.245"')
    with pytest.raises(bof.VerifyError, match="gap"):
        bof.verify_film(proj, chunks)


def test_verify_detects_overlap(tmp_path):
    _, proj, chunks = built(tmp_path)
    edit_film(proj, 'data-start="1.234"', 'data-start="1.224"')
    with pytest.raises(bof.VerifyError, match="overlap"):
        bof.verify_film(proj, chunks)


def test_verify_detects_total_mismatch(tmp_path):
    _, proj, chunks = built(tmp_path)
    edit_film(proj, 'data-duration="3.500"', 'data-duration="3.505"')
    with pytest.raises(bof.VerifyError, match="manifest sums"):
        bof.verify_film(proj, chunks)


def test_verify_allows_sub_ms_rounding(tmp_path):
    _, proj, chunks = built(tmp_path)
    edit_film(proj, 'data-duration="3.500"', 'data-duration="3.5009"')
    assert bof.verify_film(proj, chunks) == pytest.approx(sum(DURS), abs=1)


def test_verify_detects_clip_count_mismatch(tmp_path):
    _, proj, chunks = built(tmp_path)
    edit_film(proj, '<audio src="audio/04.mp3"', '<span src="audio/04.mp3"')
    edit_film(proj, 'data-duration-ms="3500"></audio>', 'data-duration-ms="3500"></span>')
    with pytest.raises(bof.VerifyError, match="clip count"):
        bof.verify_film(proj, chunks)


def test_verify_detects_deleted_audio(tmp_path):
    _, proj, chunks = built(tmp_path)
    (proj / "audio" / "02.mp3").unlink()
    with pytest.raises(bof.VerifyError, match="audio file missing"):
        bof.verify_film(proj, chunks)


def test_verify_missing_section_or_film(tmp_path):
    _, proj, chunks = built(tmp_path)
    (proj / "film.html").write_text("<html></html>")
    with pytest.raises(bof.VerifyError, match="not found"):
        bof.verify_film(proj, chunks)
    (proj / "film.html").unlink()
    with pytest.raises(bof.VerifyError, match="film.html"):
        bof.verify_film(proj, chunks)


def test_missing_source_audio_exits_1(tmp_path):
    pack = make_pack(tmp_path, create_files=False)
    assert bof.main([str(pack), str(tmp_path / "p")]) == 1


@pytest.mark.parametrize("bad", [0, -5, None, "x", True])
def test_bad_duration_rejected(tmp_path, bad):
    pack = make_pack(tmp_path)
    (pack / "manifest.json").write_text(json.dumps({"chunks": [{"file": "chunks/01.mp3", "file_duration_ms": bad}]}))
    assert bof.main([str(pack), str(tmp_path / "p")]) == 2


def test_missing_manifest_and_dir(tmp_path):
    assert bof.main([str(tmp_path), str(tmp_path / "p")]) == 2
    assert bof.main([str(tmp_path / "nope"), str(tmp_path / "p")]) == 2


def test_no_float_drift_many_chunks(tmp_path):
    pack = make_pack(tmp_path, durs=[333] * 300)
    proj = tmp_path / "p"
    assert bof.main([str(pack), str(proj)]) == 0
    assert 'data-total-ms="99900"' in (proj / "film.html").read_text(encoding="utf-8")


def test_cli_exit_codes(tmp_path):
    pack = make_pack(tmp_path)
    ok = subprocess.run([sys.executable, str(SCRIPT), str(pack), str(tmp_path / "p")], capture_output=True, text=True)
    assert ok.returncode == 0 and "OK" in ok.stdout
    bad = subprocess.run([sys.executable, str(SCRIPT), str(tmp_path / "nope"), str(tmp_path / "q")], capture_output=True, text=True)
    assert bad.returncode == 2 and "error" in bad.stderr
