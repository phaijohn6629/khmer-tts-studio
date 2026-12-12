"""តេស្តច្បាប់គណិតវិទ្យាថ្នាក់ទី ៧–១២ (MoEYS)៖ ផ្សំ, ឆ្លាស់, មុំ, វ៉ិចទ័រ, អនុគមន៍ច្រាស, សំណុំ, ដុល្លារ, spoken_text (offline)"""
import asyncio
import io
import json
import zipfile

import pytest

import tts_engine
from khmer_normalizer import auto_normalize
from text_processor import _letter_sound as L
from text_processor import normalize_math_and_numbers as n
from tts_engine import build_render_pack, build_srt, spoken_text_for


def sound(letters: str) -> str:
    return " ".join(L(c) for c in letters)


# ===== Step A/B: វចនានុក្រម + ច្បាប់ LaTeX =====
@pytest.mark.parametrize(
    "src, expected",
    [
        # បន្សំ · ចម្លាស់ · ពែមុយតាស្យុង
        (r"$\binom{n}{k}$", f"បន្សំ {sound('n')} {sound('k')}"),
        (r"$\dbinom{n}{k}$", f"បន្សំ {sound('n')} {sound('k')}"),
        (r"$\binom{5}{2}$", "បន្សំ ប្រាំ ពីរ"),
        ("$C_n^k$", f"បន្សំ {sound('n')} {sound('k')}"),
        ("$C_{n}^{k}$", f"បន្សំ {sound('n')} {sound('k')}"),
        ("$C^k_n$", f"បន្សំ {sound('n')} {sound('k')}"),
        ("$A_{10}^{3}$", "ចម្លាស់ ដប់ បី"),
        ("$A_n^k$", f"ចម្លាស់ {sound('n')} {sound('k')}"),
        ("$P_n^k$", f"ពែមុយតាស្យុង {sound('n')} {sound('k')}"),
        # ឆ្លាស់កុំផ្លិច · អង្កត់ · មុំ · វ៉ិចទ័រ
        (r"$\bar{z}$", f"{L('z')} បារ"),
        (r"$\bar{w}$", f"{L('w')} បារ"),
        (r"$\overline{AB}$", f"អង្កត់ {sound('AB')}"),
        (r"$\widehat{ABC}$", f"មុំ {sound('ABC')}"),
        (r"$\hat{A}$", f"មុំ {sound('A')}"),
        (r"$\vec{AB}$", f"វ៉ិចទ័រ {sound('AB')}"),
        (r"$\overrightarrow{AB}$", f"វ៉ិចទ័រ {sound('AB')}"),
        # អនុគមន៍ច្រាស · ត្រីកោណមាត្រច្រាស · ដេរីវេឈរតែឯង
        (r"$f^{-1}(x)$", f"អនុគមន៍ច្រាស នៃ {L('f')} នៃ {L('x')}"),
        (r"$g^{-1}(x)$", f"អនុគមន៍ច្រាស នៃ {L('g')} នៃ {L('x')}"),
        (r"$\sin^{-1} x$", f"អាកស៊ីនុស {L('x')}"),
        (r"$\cos^{-1} x$", f"អាកកូស៊ីនុស {L('x')}"),
        (r"$\tan^{-1} x$", f"អាកតង់សង់ {L('x')}"),
        ("y'", f"{L('y')} ព្រីម"),
        ("y''", f"{L('y')} សឺកុង"),
        # សំណុំ · ប្រមាណវិធីកុំផ្លិច
        (r"$\{1,2,3\}$", "សំណុំ មួយ , ពីរ , បី"),
        (r"$\mathrm{Re}(z)$", f"ផ្នែកពិត នៃ ( {L('z')} )"),
        (r"$\operatorname{Re}(z)$", f"ផ្នែកពិត នៃ ( {L('z')} )"),
        (r"$\mathrm{Im}(z)$", f"ផ្នែកនិម្មិត នៃ ( {L('z')} )"),
        (r"$\operatorname{Im}(z)$", f"ផ្នែកនិម្មិត នៃ ( {L('z')} )"),
        (r"$\arg z$", f"អាគុយម៉ង់ នៃ {L('z')}"),
        # អនុគមន៍ និងសញ្ញា
        (r"$\lg x$", f"លោការីតគោលដប់ {L('x')}"),
        (r"$\sec x$", f"សេកង់ {L('x')}"),
        (r"$\csc x$", f"កូសេកង់ {L('x')}"),
        (r"$\sinh x$", f"ស៊ីនុសអ៊ីពែបូលីក {L('x')}"),
        (r"$\cosh x$", f"កូស៊ីនុសអ៊ីពែបូលីក {L('x')}"),
        (r"$\therefore$", "ដូចនេះ"),
        (r"$\because$", "ព្រោះ"),
        (r"$\partial$", "ដេរីវេដោយផ្នែក"),
        (r"$\Sigma$", "ស៊ីកម៉ា"),
        (r"$\Omega$", "អូមេហ្គា"),
        (r"$\Pi$", "ផាយធំ"),
    ],
)
def test_grade_7_12_rules(src, expected):
    assert n(src) == expected


def test_inverse_notation_also_works_without_dollar_signs():
    assert n("f^{-1}(x)") == f"អនុគមន៍ច្រាស នៃ {L('f')} នៃ {L('x')}"
    assert n(r"\sin^{-1} x") == f"អាកស៊ីនុស {L('x')}"


# ===== ការពារចំណុចធរណីមាត្រ និងកន្សោមដើម (regression) =====
@pytest.mark.parametrize(
    "src, expected",
    [
        ("$A$", L("A")),
        ("$P$", L("P")),
        ("$C$", L("C")),
        ("$A_n$", f"{L('A')} {L('n')}"),  # មានតែ _ ឬ ^ មួយ → មិនមែនការផ្សំ
        ("$C^2$", f"{L('C')} ការ៉េ"),
        ("△ABC", f"ត្រីកោណ {sound('ABC')}"),
        ("∠ABC", f"មុំ {sound('ABC')}"),
        ("$x^{-1}$", f"{L('x')} ស្វ័យគុណ ដក មួយ"),  # មិនមែនអនុគមន៍ច្រាស
        (r"$\sin^2 x$", f"ស៊ីនុស ការ៉េ {L('x')}"),
        ("$x^{2}$", f"{L('x')} ការ៉េ"),
        (r"$\bar{x}$", f"{L('x')} បារ"),
        (r"$\vec{u}$", f"វ៉ិចទ័រ {L('u')}"),
        ("don't they'd y's", "don't they'd y's"),  # ព្រីមមិនប៉ះអក្សរកាត់អង់គ្លេស
        (r"$\frac{1}{2}$", "មួយ លើ ពីរ"),
        ("$f'(x)$", f"{L('f')} ព្រីម នៃ {L('x')}"),
        (r"$\sin x$", f"ស៊ីនុស {L('x')}"),
    ],
)
def test_geometry_labels_and_existing_math_unchanged(src, expected):
    assert n(src) == expected


def test_sec_and_lg_do_not_break_units_or_words():
    assert n("5 s") != "" and "សេកង់" not in n("5 s")
    assert n("second") == "second"


# ===== Step D: រូបិយប័ណ្ណ =====
@pytest.mark.parametrize(
    "src, expected",
    [
        ("$14.50", "ដប់បួន ដុល្លារ ហាសិប សេន"),
        ("$14.5", "ដប់បួន ដុល្លារ ហាសិប សេន"),
        ("$5", "ប្រាំ ដុល្លារ"),
        ("$5.00", "ប្រាំ ដុល្លារ"),
        ("$0.05", "សូន្យ ដុល្លារ ប្រាំ សេន"),
        ("$1,200", "មួយពាន់ ពីររយ ដុល្លារ"),
    ],
)
def test_currency_reads_dollars_and_cents(src, expected):
    assert n(src) == expected
    assert auto_normalize(src) == expected  # TTS និង auto_normalize ត្រូវគ្នា


def test_currency_does_not_swallow_math():
    assert n("$5x$") == f"ប្រាំ {L('x')}"


# ===== Step C: spoken_text (.srt/.vtt/text នៅជា LaTeX ដើម) =====
def test_spoken_text_for_reads_latex_and_drops_pause_tags():
    spoken = spoken_text_for(r"ចម្លើយ $C_n^k$ [pause: 1s] ថ្លៃ $14.50")
    assert "បន្សំ" in spoken and "ដុល្លារ" in spoken and "pause" not in spoken and "$" not in spoken
    assert spoken_text_for("") == ""


def test_srt_keeps_raw_latex():
    srt = build_srt([r"រកតម្លៃ $\binom{n}{k}$"], [(0, 1000)])
    assert r"$\binom{n}{k}$" in srt


def test_manifest_spoken_text_is_optional_and_text_stays_raw(monkeypatch):
    async def fake_decode(clip):
        return b"\0\0" * 2400

    async def fake_merge(clips, texts):
        return b"\0\0" * 4800, [(0, 100), (200, 300)][: len(clips)]

    async def fake_encode(pcm):
        return b"mp3"

    monkeypatch.setattr(tts_engine, "decode_to_pcm", fake_decode)
    monkeypatch.setattr(tts_engine, "merge_chunks", fake_merge)
    monkeypatch.setattr(tts_engine, "encode_mp3", fake_encode)
    texts = [r"$\binom{n}{k}$", "ថ្លៃ $14.50"]

    def manifest(**kw):
        pack = asyncio.run(build_render_pack([b"a", b"b"], texts, **kw))
        z = zipfile.ZipFile(io.BytesIO(pack))
        return json.loads(z.read("manifest.json")), z.read("subtitles.srt").decode()

    plain, _ = manifest()
    assert all("spoken_text" not in c for c in plain["chunks"])

    rich, srt = manifest(include_spoken_text=True)
    assert [c["text"] for c in rich["chunks"]] == texts  # LaTeX ដើម
    assert rich["chunks"][0]["spoken_text"] == f"បន្សំ {sound('n')} {sound('k')}"
    assert "ដុល្លារ ហាសិប សេន" in rich["chunks"][1]["spoken_text"]
    assert r"$\binom{n}{k}$" in srt
