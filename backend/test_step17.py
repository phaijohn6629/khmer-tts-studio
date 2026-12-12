"""តេស្ត Step 1.7៖ Re-take (fresh), render-pack ពហុអ្នកនិយាយ, Sync to Local Folder (offline) — pytest test_step17.py"""
import io
import json
import shutil
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import main
import tts_engine
from local_export import DEFAULT_EXPORT_DIR, resolve_export_dir
from main import app
from test_step16 import padded_clip

client = TestClient(app)
needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ត្រូវការ FFmpeg")
CLIP = None


@pytest.fixture
def provider(monkeypatch):
    """Provider ក្លែងក្លាយ — កត់ត្រា voice/style នៃការហៅនីមួយៗ"""
    global CLIP
    CLIP = CLIP or padded_clip(0.1, 0.4, 0.1)

    class P:
        name = "standard"
        calls = []

        def is_configured(self):
            return True

        async def synthesize(self, segments, voice_key, rate, pitch, volume="+0%", **options):
            P.calls.append({"voice": voice_key, "style": options.get("voice_style"), "rate": rate})
            return CLIP

    P.calls = []
    monkeypatch.setattr(tts_engine, "get_provider", lambda engine: P())
    tts_engine.cache_clear()
    yield P
    tts_engine.cache_clear()


# ===== Re-take =====
def test_fresh_bypasses_cache_and_replaces_it(provider):
    body = {"text": "សួស្តីពិភពលោក", "studio": False}
    assert client.post("/api/tts", json=body).headers["X-Cache"] == "MISS"
    assert client.post("/api/tts", json=body).headers["X-Cache"] == "HIT"
    assert len(provider.calls) == 1
    retake = client.post("/api/tts", json={**body, "fresh": True})
    assert retake.headers["X-Cache"] == "MISS" and len(provider.calls) == 2
    assert client.post("/api/tts", json=body).headers["X-Cache"] == "HIT"  # take ថ្មីត្រូវបានរក្សាទុក


# ===== Multi-speaker render-pack =====
SCRIPT = "[គ្រូ]: សួស្តីសិស្សៗ។\n[សិស្ស]: សួស្តីគ្រូ។\n[គ្រូ]: ចាប់ផ្តើមមេរៀន។"
VOICES = {"គ្រូ": {"voice": "male"}, "សិស្ស": {"voice": "female", "rate": "+10%"}}


@needs_ffmpeg
def test_render_pack_multi_speaker_script(provider):
    res = client.post("/api/v1/render-pack", json={"script": SCRIPT, "speaker_voices": VOICES, "studio": False})
    assert res.status_code == 200, res.text
    manifest = json.loads(zipfile.ZipFile(io.BytesIO(res.content)).read("manifest.json"))
    assert [c["speaker"] for c in manifest["chunks"]] == ["គ្រូ", "សិស្ស", "គ្រូ"]
    assert manifest["speakers"] == ["គ្រូ", "សិស្ស"]
    assert [c["voice"] for c in provider.calls] == ["male", "female", "male"]
    assert provider.calls[1]["rate"] == "+10%"
    assert all("[" not in c["text"] for c in manifest["chunks"])


@needs_ffmpeg
def test_render_pack_multi_speaker_chunks_and_narrator(provider):
    voices = {"គ្រូ": {"voice": "narrator"}}
    res = client.post("/api/v1/render-pack", json={
        "chunks": ["[គ្រូ]: មួយ។\n[សិស្ស]: ពីរ។", "បន្តវេនសិស្ស។"], "speaker_voices": voices, "studio": False, "voice": "female",
    })
    assert res.status_code == 200, res.text
    manifest = json.loads(zipfile.ZipFile(io.BytesIO(res.content)).read("manifest.json"))
    assert [c["speaker"] for c in manifest["chunks"]] == ["គ្រូ", "សិស្ស", "សិស្ស"]
    assert provider.calls[0]["voice"] == "male"
    kw = main._speaker_kw({"voice_key": "female", "voice_style": None}, main.SpeakerVoice(voice="narrator"), "voxcpm")
    assert kw["voice_key"] == "male" and kw["voice_style"] == "narrator"
    gem = main._speaker_kw({"style_prompt": None}, main.SpeakerVoice(style_prompt="ញញឹម"), "gemini")
    assert gem["style_prompt"] == "ញញឹម"
    assert main._speaker_kw({"style_prompt": None}, main.SpeakerVoice(style_prompt="ញញឹម"), "standard")["style_prompt"] is None
    assert provider.calls[1]["voice"] == "female"  # អ្នកនិយាយដែលមិនបានកំណត់ → តម្លៃទូទៅ


@needs_ffmpeg
def test_render_pack_without_speakers_is_unchanged(provider):
    res = client.post("/api/v1/render-pack", json={"chunks": ["សួស្តី", "លាហើយ"], "studio": False})
    manifest = json.loads(zipfile.ZipFile(io.BytesIO(res.content)).read("manifest.json"))
    assert all("speaker" not in c for c in manifest["chunks"]) and "speakers" not in manifest


def test_speaker_voices_validation():
    bad_voice = client.post("/api/v1/render-pack", json={"script": SCRIPT, "speaker_voices": {"គ្រូ": {"voice": "robot"}}})
    assert bad_voice.status_code == 422
    too_many = {f"s{i}": {"voice": "male"} for i in range(13)}
    assert client.post("/api/v1/render-pack", json={"script": SCRIPT, "speaker_voices": too_many}).status_code == 422
    long_name = {"x" * 31: {"voice": "male"}}
    assert client.post("/api/v1/render-pack", json={"script": SCRIPT, "speaker_voices": long_name}).status_code == 400


def test_batch_json_includes_speaker(provider):
    res = client.post("/api/tts/batch", json={"script": SCRIPT, "speaker_voices": VOICES, "studio": False})
    assert res.status_code == 200
    assert [c["speaker"] for c in res.json()["chunks"]] == ["គ្រូ", "សិស្ស", "គ្រូ"]


# ===== Sync to Local Folder =====
def test_resolve_export_dir_stays_inside_home(tmp_path):
    from fastapi import HTTPException

    assert resolve_export_dir(None) == (Path.home() / "Movies" / "KhmerTTS_Exports").resolve()
    assert DEFAULT_EXPORT_DIR.startswith("~/Movies/")
    for bad in ("/etc", "/", "~", "relative/path", "~/../../etc"):
        with pytest.raises(HTTPException):
            resolve_export_dir(bad)


@needs_ffmpeg
def test_local_sync_refused_without_admin_mode(provider, monkeypatch):
    monkeypatch.delenv("ADMIN_MODE", raising=False)
    assert client.get("/api/local-export").json() == {"available": False, "default_dir": None}
    res = client.post("/api/v1/render-pack", json={"chunks": ["សួស្តី"], "studio": False, "sync_to_local": True})
    assert res.status_code == 403 and not provider.calls  # បដិសេធមុនចំណាយ


@needs_ffmpeg
def test_local_sync_writes_zip_and_folder(provider, monkeypatch, tmp_path):
    import local_export

    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("ADMIN_MODE", "1")
    monkeypatch.setattr(local_export, "is_local", lambda request: True)
    monkeypatch.setattr("api_keys.is_local", lambda request: True)
    assert client.get("/api/local-export").json()["available"] is True

    res = client.post("/api/v1/render-pack", json={
        "script": SCRIPT, "speaker_voices": VOICES, "studio": False, "sync_to_local": True, "local_dir": "~/Movies/Out",
    })
    assert res.status_code == 200, res.text
    out = home / "Movies" / "Out"
    zips, folders = list(out.glob("*.zip")), [p for p in out.iterdir() if p.is_dir()]
    assert len(zips) == 1 and len(folders) == 1
    assert zips[0].read_bytes() == res.content
    assert (folders[0] / "manifest.json").exists() and len(list((folders[0] / "chunks").glob("*.mp3"))) == 3

    outside = client.post("/api/v1/render-pack", json={"chunks": ["សួស្តី"], "studio": False, "sync_to_local": True, "local_dir": "/etc"})
    assert outside.status_code == 400
