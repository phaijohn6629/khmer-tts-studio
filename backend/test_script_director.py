"""តេស្តអ្នកបំបែកស្គ្រីប (offline) — រត់ដោយ: python test_script_director.py ឬ pytest test_script_director.py"""
import os

from script_director import _math_spans, fallback_split, mask_math, prepare_script, restore_math

FORMULAS = [
    r"$x^2 + 3x - 5 = 0$",
    r"$$\int_0^1 x^2 \, dx = \frac{1}{3}。 \quad y = 2$$",
    r"\(f(x) = \frac{1}{x} ? 0 : 1\)",
    "$$\na = b + c\n\n= d។ e\n$$",
    r"\[ \lim_{x \to 0} \frac{\sin x}{x} = 1 \]",
]


def _squash(text: str) -> str:
    return "".join(text.split())


def test_never_splits_inside_math():
    text = " ".join(f"យើងពិនិត្យសមីការ {f} ជាមួយគ្នា។" for f in FORMULAS)
    # សាក max_chars តូចៗជាច្រើន ដើម្បីបង្ខំឱ្យកាត់ជិតរូបមន្ត
    for max_chars in range(5, 220):
        chunks = fallback_split(text, max_chars)
        for formula in FORMULAS:
            assert sum(c.count(formula) for c in chunks) == 1, (max_chars, formula, chunks)
        assert _squash("".join(chunks)) == _squash(text), (max_chars, chunks)


def test_long_formula_without_spaces_stays_whole():
    formula = "$" + "+".join(["x"] * 100) + "$"
    chunks = fallback_split("គណនា" + formula + "ឥឡូវនេះ", 50)
    assert formula in chunks, chunks


def test_respects_max_chars_and_paragraphs():
    text = "នេះជាប្រយោគសាកល្បងមួយ។ " * 30 + "\n\nកថាខណ្ឌថ្មី។"
    chunks = fallback_split(text, 200)
    assert all(len(c) <= 200 for c in chunks), [len(c) for c in chunks]
    assert chunks[-1] == "កថាខណ្ឌថ្មី។"
    assert all(c.endswith("។") for c in chunks)


def test_factorial_and_etc_are_not_sentence_ends():
    assert fallback_split("គណនា 5! + 2 ។ល។ ទៀត។", 200) == ["គណនា 5! + 2 ។ល។ ទៀត។"]
    assert all("។ល។" in c or "ល" not in c for c in fallback_split("ផ្លែឈើ ។ល។ " * 10, 30))


def test_currency_is_not_math():
    assert _math_spans("តម្លៃ $5 ហើយ $10។") == []
    assert len(_math_spans("តម្លៃ $5 ហើយ $x + 1$។")) == 1


def test_khmer_without_spaces_keeps_clusters():
    chunks = fallback_split("ស្ត្រី" * 40, 23)
    assert "".join(chunks) == "ស្ត្រី" * 40
    assert all(c.startswith("ស") for c in chunks), chunks


def test_math_masking_round_trip():
    text = "តម្លៃ $5។ " + " និង ".join(FORMULAS)
    masked, formulas = mask_math(text)
    assert formulas == FORMULAS and "$5" in masked and "\\frac" not in masked
    assert restore_math([masked], formulas) == [text]
    for broken in (masked.replace("[[M2]]", ""), masked + "[[M1]]", masked + "[[M9]]"):
        try:
            restore_math([broken], formulas)
        except ValueError:
            continue
        raise AssertionError(broken)


def test_fallback_mode_without_api_key():
    saved = os.environ.pop("GEMINI_API_KEY", None)
    try:
        assert prepare_script("សួស្តី។") == {"chunks": ["សួស្តី។"], "mode": "fallback"}
    finally:
        if saved is not None:
            os.environ["GEMINI_API_KEY"] = saved


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("✅", name)
