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
    assert doc.startswith("<!doctype html>") and 'name="viewport"' in doc
    assert doc.count("<section>") == 1  # one track
    ats = re.findall(r'at="([\d.]+)"', doc)
    srcs = re.findall(r'src="([^"]+)"', doc)
    assert ats == ["0.000", "1.234", "3.235", "4.234"]
    assert srcs == [
        "assets/khmer-tts/01.mp3#t=0,1.234", "assets/khmer-tts/02.mp3#t=0,2.001",
        "assets/khmer-tts/03.mp3#t=0,0.999", "assets/khmer-tts/04.mp3#t=0,3.500",
    ]
    assert 'id="khmer-tts-01"' in doc and 'id="khmer-tts-04"' in doc


def test_assets_and_unified_captions_written(tmp_path):
    _, proj, _ = built(tmp_path)
    d = proj / "assets" / "khmer-tts"
    for i in range(1, 5):
        assert (d / f"{i:02d}.mp3").is_file()
        assert not (d / f"{i:02d}.vtt").exists()  # no per-chunk captions
    vtt = (d / "captions.vtt").read_text(encoding="utf-8")
    assert vtt.startswith("WEBVTT\n\n")
    assert re.findall(r"^(\S+) --> (\S+)$", vtt, re.MULTILINE) == [
        ("00:00:00.000", "00:00:01.234"), ("00:00:01.234", "00:00:03.235"),
        ("00:00:03.235", "00:00:04.234"), ("00:00:04.234", "00:00:07.734"),
    ]
    assert "&lt;b&gt;" in vtt  # text escaped


def test_stale_per_chunk_vtt_removed(tmp_path):
    pack = make_pack(tmp_path)
    proj = tmp_path / "p"
    (proj / "assets" / "khmer-tts").mkdir(parents=True)
    (proj / "assets" / "khmer-tts" / "01.vtt").write_text("WEBVTT\n")
    assert bof.main([str(pack), str(proj)]) == 0
    assert not (proj / "assets" / "khmer-tts" / "01.vtt").exists()


def test_captions_skip_empty_text_but_keep_time(tmp_path):
    chunks = [{"file": "a.mp3", "text": "one", "file_duration_ms": 1000},
              {"file": "b.mp3", "text": "  ", "file_duration_ms": 500},
              {"file": "c.mp3", "text": "two\n\nthree", "file_duration_ms": 2000}]
    vtt = bof.build_captions(chunks)
    assert "00:00:01.500 --> 00:00:03.500\ntwo\nthree\n" in vtt
    assert vtt.count("-->") == 2


def test_long_timeline_uses_hours(tmp_path):
    assert bof.build_captions([{"file": "a.mp3", "text": "x", "file_duration_ms": 3_661_001}]).count("01:01:01.001") == 1


def test_verify_captions_detects_drift_and_missing(tmp_path):
    _, proj, chunks = built(tmp_path)
    assert bof.verify_captions(proj, chunks) == 4
    cap = proj / "assets" / "khmer-tts" / "captions.vtt"
    cap.write_text(cap.read_text(encoding="utf-8").replace("00:00:03.235 -->", "00:00:03.300 -->"), encoding="utf-8")
    with pytest.raises(bof.VerifyError, match="caption cue 3"):
        bof.verify_captions(proj, chunks)
    cap.unlink()
    with pytest.raises(bof.VerifyError, match="captions.vtt"):
        bof.verify_captions(proj, chunks)


MANUAL = (
    '<section>\n  <audio id="music" src="assets/bgm.mp3#t=0,30" at="0" fade-in="1" fade-out="2" volume="0.2"></audio>\n</section>\n'
    '<section>\n  <img id="logo" src="assets/logo.png#t=0,5" at="0">\n</section>\n'
    '<section>\n  <div id="overlay" at="2">Title</div>\n</section>\n'
)


def test_rerun_preserves_manual_tracks_byte_for_byte(tmp_path):
    pack = make_pack(tmp_path)
    proj = tmp_path / "p"
    proj.mkdir()
    (proj / "film.html").write_text(f"<!doctype html><html><body>\n{MANUAL}</body></html>", encoding="utf-8")
    assert bof.main([str(pack), str(proj)]) == 0
    first = (proj / "film.html").read_text(encoding="utf-8")
    assert bof.main([str(pack), str(proj)]) == 0
    second = (proj / "film.html").read_text(encoding="utf-8")
    assert first == second  # idempotent
    assert MANUAL in second
    assert second.count("<section>") == 4 and second.count('id="khmer-tts-') == 4


def test_rerun_with_changed_manifest_replaces_only_narration(tmp_path):
    proj = tmp_path / "p"
    proj.mkdir()
    (proj / "film.html").write_text(f"<!doctype html><html><body>\n{MANUAL}</body></html>", encoding="utf-8")
    assert bof.main([str(make_pack(tmp_path)), str(proj)]) == 0
    pack2 = make_pack(tmp_path / "v2", durs=[500, 700])
    assert bof.main([str(pack2), str(proj)]) == 0
    doc = (proj / "film.html").read_text(encoding="utf-8")
    assert MANUAL in doc and doc.count('id="khmer-tts-') == 2
    assert (proj / "assets" / "khmer-tts" / "captions.vtt").read_text(encoding="utf-8").count("-->") == 2


def test_existing_film_preserved_and_rerun_replaces_track(tmp_path):
    pack = make_pack(tmp_path)
    proj = tmp_path / "p"
    proj.mkdir()
    (proj / "film.html").write_text(
        '<!doctype html><html><body>\n<section>\n<img src="assets/a.png#t=0,3">\n</section>\n</body></html>'
    )
    assert bof.main([str(pack), str(proj)]) == 0
    assert bof.main([str(pack), str(proj)]) == 0
    doc = (proj / "film.html").read_text(encoding="utf-8")
    assert 'src="assets/a.png#t=0,3"' in doc
    assert doc.count("<section>") == 2 and doc.count("<audio") == 4


def test_verify_returns_total(tmp_path):
    _, proj, chunks = built(tmp_path)
    assert bof.verify_film(proj, chunks) == sum(DURS)


def test_verify_detects_gap(tmp_path):
    _, proj, chunks = built(tmp_path)
    edit_film(proj, 'at="3.235"', 'at="3.245"')
    with pytest.raises(bof.VerifyError, match="gap"):
        bof.verify_film(proj, chunks)


def test_verify_detects_overlap(tmp_path):
    _, proj, chunks = built(tmp_path)
    edit_film(proj, 'at="1.234"', 'at="1.224"')
    with pytest.raises(bof.VerifyError, match="overlap"):
        bof.verify_film(proj, chunks)


def test_verify_detects_total_mismatch(tmp_path):
    _, proj, chunks = built(tmp_path)
    edit_film(proj, "04.mp3#t=0,3.500", "04.mp3#t=0,3.505")
    with pytest.raises(bof.VerifyError, match="manifest sums"):
        bof.verify_film(proj, chunks)


def test_verify_allows_sub_ms_rounding(tmp_path):
    _, proj, chunks = built(tmp_path)
    edit_film(proj, "04.mp3#t=0,3.500", "04.mp3#t=0,3.5009")
    assert bof.verify_film(proj, chunks) == pytest.approx(sum(DURS), abs=1)


def test_verify_speed_changes_length(tmp_path):
    _, proj, chunks = built(tmp_path)
    edit_film(proj, 'at="4.234"', 'at="4.234" speed="2"')
    with pytest.raises(bof.VerifyError, match="manifest sums"):
        bof.verify_film(proj, chunks)


def test_verify_requires_out_point(tmp_path):
    _, proj, chunks = built(tmp_path)
    edit_film(proj, "04.mp3#t=0,3.500", "04.mp3")
    with pytest.raises(bof.VerifyError, match="#t=in,out"):
        bof.verify_film(proj, chunks)


def test_verify_detects_clip_count_mismatch(tmp_path):
    _, proj, chunks = built(tmp_path)
    edit_film(proj, '<audio id="khmer-tts-04"', '<audio id="other-04"')
    with pytest.raises(bof.VerifyError, match="clip count"):
        bof.verify_film(proj, chunks)


def test_verify_detects_deleted_audio(tmp_path):
    _, proj, chunks = built(tmp_path)
    (proj / "assets" / "khmer-tts" / "02.mp3").unlink()
    with pytest.raises(bof.VerifyError, match="audio file missing"):
        bof.verify_film(proj, chunks)


def test_verify_missing_clips_or_film(tmp_path):
    _, proj, chunks = built(tmp_path)
    (proj / "film.html").write_text("<html></html>")
    with pytest.raises(bof.VerifyError, match="no <audio"):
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
    doc = (proj / "film.html").read_text(encoding="utf-8")
    assert 'id="khmer-tts-300" src="assets/khmer-tts/300.mp3#t=0,0.333" at="99.567"' in doc


def test_cli_exit_codes(tmp_path):
    pack = make_pack(tmp_path)
    ok = subprocess.run([sys.executable, str(SCRIPT), str(pack), str(tmp_path / "p")], capture_output=True, text=True)
    assert ok.returncode == 0 and "OK" in ok.stdout
    bad = subprocess.run([sys.executable, str(SCRIPT), str(tmp_path / "nope"), str(tmp_path / "q")], capture_output=True, text=True)
    assert bad.returncode == 2 and "error" in bad.stderr
