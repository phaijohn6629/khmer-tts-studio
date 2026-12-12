"""Smart Khmer Text Normalizer — បំប្លែងលេខ រូបិយប័ណ្ណ ភាគរយ កាលបរិច្ឆេទ និងឯកតា ទៅជាពាក្យខ្មែរសម្រាប់អាន។
ផ្អែកលើច្បាប់ (គ្មាន AI)។ រក្សាដដែលទាំងស្រុង៖ រូបមន្ត $...$ / $$...$$ / \\(...\\), ស្លាក [pause: Xs]
និងស្លាកអ្នកនិយាយ [គ្រូ]: … ។ លទ្ធផលអាចដាក់ត្រឡប់ក្នុងកម្មវិធីនិពន្ធវិញបាន (ហៅម្តងទៀតមិនប្តូរអ្វីទៀតទេ)។
"""
import calendar
import re
from typing import List, Tuple

from khmer_math_lexicon import (
    CURRENCY_CENT,
    CURRENCY_DOLLAR,
    CURRENCY_RIEL,
    DATE_DAY_WORD,
    DATE_MONTH_WORD,
    DATE_YEAR_WORD,
    KHMER_MONTHS,
    NORMALIZER_UNITS,
    PERCENT_WORD,
)
from text_processor import (
    _CURRENCY,
    _PAUSE_TAG,
    SPEAKER_TAG,
    KHMER_DIGITS,
    _decimal_to_khmer,
    math_spans,
    number_to_khmer_words,
    speaker_name,
)

_D = "0-9០-៩"  # ខ្ទង់ឡាតាំង ឬខ្មែរ
_NOT_LATIN_OR_DIGIT = rf"A-Za-z{_D}_"
MAX_WORDS_DIGITS = 12  # វែងជាងនេះ (ឬចាប់ផ្តើមដោយ 0) អានម្តងមួយខ្ទង់ ដូចលេខទូរស័ព្ទ

# លេខទាំងមូល ឬទសភាគ — ទទួល 1,200 / 12.5 / ១២៣ ប៉ុន្តែមិនប៉ះ v1.2, H2O, 3,5
_NUMBER = (
    rf"(?<![{_NOT_LATIN_OR_DIGIT}.,])"
    rf"([{_D}]{{1,3}}(?:,[{_D}]{{3}})+|[{_D}]+)(?:\.([{_D}]+))?"
    rf"(?![{_NOT_LATIN_OR_DIGIT}]|[.,][{_D}])"
)
_NUMBER_RE = re.compile(_NUMBER)


def _digits(text: str) -> str:
    return text.translate(KHMER_DIGITS).replace(",", "")


def _spell_digits(text: str) -> str:
    return " ".join(number_to_khmer_words(d) for d in _digits(text))


def _integer_words(text: str) -> str:
    digits = _digits(text)
    if len(digits) > MAX_WORDS_DIGITS or (len(digits) > 1 and digits[0] == "0"):
        return _spell_digits(digits)
    return number_to_khmer_words(digits)


def _number_words(whole: str, frac: str = "") -> str:
    """12 → ដប់ពីរ, 12.5 → ដប់ពីរ ក្បៀស ប្រាំ"""
    if not frac:
        return _integer_words(whole)
    match = re.match(r"(.+)\.(.+)", f"{_digits(whole)}.{_digits(frac)}")
    return _decimal_to_khmer(match).strip()


def _number_to_words(match: "re.Match") -> str:
    return _number_words(match.group(1), match.group(2) or "")


# ===== កាលបរិច្ឆេទ =====
_DATE_DMY = re.compile(rf"(?<![{_D}/.\-])([{_D}]{{1,2}})([/.\-])([{_D}]{{1,2}})\2([{_D}]{{4}})(?![{_D}]|[/.\-][{_D}])")
_DATE_ISO = re.compile(rf"(?<![{_D}/.\-])([{_D}]{{4}})-([{_D}]{{1,2}})-([{_D}]{{1,2}})(?![{_D}]|-[{_D}])")
_AFTER_DAY_WORD = re.compile(r"ថ្ងៃ(?:ទី)?[^\S\n]*$")


def _date_words(match: "re.Match", day: str, month: str, year: str) -> str:
    d, m = int(_digits(day)), int(_digits(month))
    y = int(_digits(year))
    if y < 1 or not (1 <= m <= 12 and 1 <= d <= calendar.monthrange(y, m)[1]):
        return match.group(0)  # កាលបរិច្ឆេទមិនពិត (31/02, 99/99) → ទុកឱ្យជាលេខធម្មតា
    prefix = "" if _AFTER_DAY_WORD.search(match.string[: match.start()]) else f"{DATE_DAY_WORD} "
    return (
        f"{prefix}{number_to_khmer_words(str(d))} {DATE_MONTH_WORD}{KHMER_MONTHS[m]} "
        f"{DATE_YEAR_WORD}{number_to_khmer_words(_digits(year))}"
    )


# ===== រូបិយប័ណ្ណ =====
def _currency_words(match: "re.Match") -> str:
    whole, frac = _digits(match.group(1)), _digits(match.group(2) or "")
    if not frac or len(frac) > 2:
        # $5 → "ប្រាំ ដុល្លារ" | $1.999 → ទសភាគធម្មតា
        return f"{_number_words(whole, frac)} {CURRENCY_DOLLAR}"
    cents = int(frac.ljust(2, "0"))  # $14.5 = 50 សេន
    dollars = f"{_integer_words(whole)} {CURRENCY_DOLLAR}"
    return f"{dollars} {number_to_khmer_words(str(cents))} {CURRENCY_CENT}" if cents else dollars


_RIEL = re.compile(rf"(?<![{_NOT_LATIN_OR_DIGIT}.,])([{_D}]{{1,3}}(?:,[{_D}]{{3}})+|[{_D}]+)[^\S\n]*៛|៛[^\S\n]*([{_D}]{{1,3}}(?:,[{_D}]{{3}})+|[{_D}]+)")

# ===== ភាគរយ =====
_PERCENT = re.compile(
    rf"(?<![{_NOT_LATIN_OR_DIGIT}.,])([{_D}]{{1,3}}(?:,[{_D}]{{3}})+|[{_D}]+)(?:\.([{_D}]+))?[^\S\n]*[%％]"
)

# ===== ឯកតា =====
_UNIT_ALT = "|".join(re.escape(u) for u, _ in NORMALIZER_UNITS)  # តាមលំដាប់ក្នុង lexicon
_UNIT_WORDS = dict(NORMALIZER_UNITS)
_NUMBER_UNIT = re.compile(
    rf"(?<![{_NOT_LATIN_OR_DIGIT}.,])([{_D}]{{1,3}}(?:,[{_D}]{{3}})+|[{_D}]+)(?:\.([{_D}]+))?"
    rf"[^\S\n]*({_UNIT_ALT})(?![A-Za-z²³/])"
)
# ឯកតាឈរដាច់ (គ្មានលេខ)៖ យកតែឯកតាច្រើនតួ ដើម្បីកុំច្រលំ m, g, l ជាអក្សរធម្មតា
_LONG_UNIT_ALT = "|".join(re.escape(u) for u, _ in NORMALIZER_UNITS if len(u) > 1 and u[0].isalpha())
_STANDALONE_UNIT = re.compile(rf"(?<![A-Za-z{_D}/])({_LONG_UNIT_ALT})(?![A-Za-z²³/])")


def _number_unit_words(match: "re.Match") -> str:
    return f"{_number_words(match.group(1), match.group(2) or '')} {_UNIT_WORDS[match.group(3)]}"


def _normalize_plain(text: str) -> str:
    """ប្រើលើអត្ថបទធម្មតា (ក្រៅប្លុកដែលត្រូវការពារ)។ លំដាប់សំខាន់៖ ជាក់លាក់មុន លេខទូទៅចុងក្រោយ"""
    text = _DATE_ISO.sub(lambda m: _date_words(m, m.group(3), m.group(2), m.group(1)), text)
    text = _DATE_DMY.sub(lambda m: _date_words(m, m.group(1), m.group(3), m.group(4)), text)
    text = _CURRENCY.sub(lambda m: f" {_currency_words(m)} ", text)
    text = _RIEL.sub(lambda m: f" {_integer_words(m.group(1) or m.group(2))} {CURRENCY_RIEL} ", text)
    text = _PERCENT.sub(lambda m: f" {_number_words(m.group(1), m.group(2) or '')} {PERCENT_WORD} ", text)
    text = _NUMBER_UNIT.sub(lambda m: f" {_number_unit_words(m)} ", text)
    text = _STANDALONE_UNIT.sub(lambda m: f" {_UNIT_WORDS[m.group(1)]} ", text)
    text = _NUMBER_RE.sub(lambda m: f" {_number_to_words(m)} ", text)
    return text


def _protected_spans(text: str) -> List[Tuple[int, int]]:
    """ទីតាំងដែលត្រូវរក្សាដដែល៖ រូបមន្ត, ស្លាក [pause], ស្លាកអ្នកនិយាយ (តាមលំដាប់ មិនត្រួតគ្នា)"""
    spans = list(math_spans(text)) + [m.span() for m in _PAUSE_TAG.finditer(text)]
    spans += [m.span() for m in SPEAKER_TAG.finditer(text) if speaker_name(m.group(1))]
    spans.sort()
    merged: List[Tuple[int, int]] = []
    for start, end in spans:
        if merged and start < merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _tidy(text: str) -> str:
    """ដកឃ្លាដែលបន្ថែមដោយការជំនួស ត្រូវបង្រួម (រក្សា \\n) ហើយកុំមានដកឃ្លាមុនវណ្ណយុត្តិ"""
    text = re.sub(r"[^\S\n]{2,}", " ", text)
    return re.sub(r"[^\S\n]+([។៖?!,;])", r"\1", text)


def auto_normalize(text: str) -> str:
    """អត្ថបទ → អត្ថបទដែលលេខ/រូបិយប័ណ្ណ/ភាគរយ/កាលបរិច្ឆេទ/ឯកតាត្រូវបានសរសេរជាពាក្យខ្មែរ"""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    out: List[str] = []
    last = 0
    for start, end in _protected_spans(text):
        out.append(_tidy(_normalize_plain(text[last:start])))
        out.append(text[start:end])  # រក្សាដដែល
        last = end
    out.append(_tidy(_normalize_plain(text[last:])))
    # ដកឃ្លាដែលបន្ថែមជាប់ស្លាក/រូបមន្ត មិនបំផ្លាញអត្ថបទដើម៖ បង្រួមតែដកឃ្លាដែលយើងបន្ថែមត្រង់ដើមបន្ទាត់/ចុងបន្ទាត់
    return re.sub(r"(?m)^[^\S\n]+|[^\S\n]+$", "", "".join(out)).strip()

