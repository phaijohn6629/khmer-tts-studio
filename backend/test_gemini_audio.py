"""តេស្តការសម្អាត PCM របស់ Gemini (offline) — រត់ដោយ: pytest test_gemini_audio.py"""
from array import array

from providers.gemini import SAMPLE_RATE, _clean_pcm, _extract_pcm

LEAD = SAMPLE_RATE * 60 // 1000
TAIL = SAMPLE_RATE * 100 // 1000


def _clean(values):
    out = array("h")
    out.frombytes(_clean_pcm(array("h", values).tobytes()))
    return out


def test_pads_with_digital_silence():
    out = _clean([1000, -1000] * 2400)
    assert len(out) == LEAD + 4800 + TAIL
    assert not any(out[:LEAD])
    assert not any(out[-TAIL:])


def test_removes_dc_offset():
    body = _clean([3000, 1000] * 2400)[LEAD:-TAIL]
    middle = body[1000:-1000]
    assert sum(middle) == 0
    assert max(middle) == 1000


def test_fades_start_and_end_at_zero():
    body = _clean([10000, -10000] * 2400)[LEAD:-TAIL]
    assert body[0] == 0 and body[-1] == 0
    assert abs(body[240]) < abs(body[480]) == 10000  # fade-in 20ms
    assert abs(body[-361]) < abs(body[-721]) == 10000  # fade-out 30ms


def test_short_empty_and_odd_length_input():
    assert _clean_pcm(b"") == b""
    assert len(_clean([500] * 10)) == LEAD + 10 + TAIL
    assert len(_clean_pcm(b"\x01\x00\x02")) == (LEAD + 1 + TAIL) * 2


def test_clipping_stays_in_range():
    _clean([32767] * 1000 + [-32768] * 3000)


def _chunk(name, body):
    return name + len(body).to_bytes(4, "little") + body + bytes(len(body) % 2)


def test_extracts_only_wav_data_chunk():
    pcm = array("h", [1, -2, 3]).tobytes()
    body = b"WAVE" + _chunk(b"fmt ", bytes(16)) + _chunk(b"data", pcm) + _chunk(b"C2PA", b"metadata")
    assert _extract_pcm(_chunk(b"RIFF", body)) == pcm


def test_raw_pcm_passes_through():
    pcm = array("h", [1, -2, 3]).tobytes()
    assert _extract_pcm(pcm) == pcm
