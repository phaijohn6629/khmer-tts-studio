"""សំឡេងគំរូពី Voice Profile ក្នុង Browser → /api/tts → VoxCPM2 (គ្មានការហៅបណ្តាញពិត)"""
import base64
import io
import json

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

import main
from providers import voxcpm

WAV = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 28


def _capture_payload(monkeypatch, **kwargs):
    sent = {}

    def fake_urlopen(req, timeout):
        sent.update(json.loads(req.data))
        return io.BytesIO(b"audio")

    monkeypatch.setattr(voxcpm.urllib.request, "urlopen", fake_urlopen)
    voxcpm._generate_remote_audio("សួស្តី", "female", remote_url="https://x.modal.run", **kwargs)
    return sent


def test_browser_reference_is_sent_to_remote_server(monkeypatch):
    sent = _capture_payload(monkeypatch, prompt_wav_bytes=WAV, prompt_text="អត្ថបទគំរូ")
    assert base64.b64decode(sent["prompt_wav_b64"]) == WAV
    assert sent["prompt_text"] == "អត្ថបទគំរូ"


def test_missing_transcript_uses_default(monkeypatch):
    sent = _capture_payload(monkeypatch, prompt_wav_bytes=WAV)
    assert sent["prompt_text"] == voxcpm.DEFAULT_PROMPT_TEXT


def test_no_reference_means_voice_design(monkeypatch):
    monkeypatch.delenv("VOXCPM_PROMPT_WAV", raising=False)
    assert "prompt_wav_b64" not in _capture_payload(monkeypatch)


def test_decode_reference_wav():
    assert main.decode_reference_wav(base64.b64encode(WAV).decode()) == WAV
    assert main.decode_reference_wav(None) is None


@pytest.mark.parametrize("bad", ["not base64!!", base64.b64encode(b"ID3 mp3 data").decode()])
def test_decode_reference_rejects_non_wav(bad):
    with pytest.raises(HTTPException) as err:
        main.decode_reference_wav(bad)
    assert err.value.status_code == 400


def test_reference_size_limit():
    with pytest.raises(ValidationError):
        main.TTSRequest(text="a", prompt_wav_b64="A" * (main.MAX_REFERENCE_B64_CHARS + 1))
