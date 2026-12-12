import re
from typing import List, Optional, Tuple

# រយៈពេលផ្អាក (មិល្លីវិនាទី)
PARAGRAPH_PAUSE_MS = 700  # កថាខណ្ឌថ្មី (\n\n)
SENTENCE_PAUSE_MS = 450  # ។ ? ! ឬចុះបន្ទាត់
COLON_PAUSE_MS = 280  # ៖


def clean_khmer_text(text: str) -> str:
    """សម្អាតអត្ថបទខ្មែរ លុបតួអក្សរសំរាម និងរៀបចំដកឃ្លាឱ្យស្អាត។"""
    if not text:
        return ""
    # លុបតួអក្សរត្រួតពិនិត្យដែលមើលមិនឃើញ (លើកលែងតែ \n និង \t)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    # បង្រួមចន្លោះដកឃ្លាច្រើនឱ្យនៅសល់តែមួយ
    text = re.sub(r"[ \t]+", " ", text)
    # រក្សាការបំបែកកថាខណ្ឌ ហើយបង្រួមបន្ទាត់ទទេច្រើនជួរឱ្យនៅសល់ត្រឹម ១
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def split_pause_segments(text: str) -> List[Tuple[str, int]]:
    """
    បំបែកអត្ថបទ (ដែលបាន normalize រួច) ជាកំណាត់ៗ ព្រមទាំងរយៈពេលផ្អាកបន្ទាប់ពីកំណាត់នីមួយៗ។
    កំណាត់ចុងក្រោយមានរយៈពេលផ្អាក 0។
    """
    parts = re.split(r"([។?!៖\n][។?!៖\s]*)", clean_khmer_text(text))
    segments: List[Tuple[str, int]] = []

    for i in range(0, len(parts), 2):
        delimiter = parts[i + 1] if i + 1 < len(parts) else ""

        if delimiter.count("\n") >= 2:
            pause = PARAGRAPH_PAUSE_MS
        elif re.search(r"[។?!\n]", delimiter):
            pause = SENTENCE_PAUSE_MS
        elif delimiter:
            pause = COLON_PAUSE_MS
        else:
            pause = 0

        # រក្សាសញ្ញាវណ្ណយុត្តិ ដើម្បីឱ្យសំឡេងឡើងចុះត្រឹមត្រូវ
        segment = (parts[i] + re.sub(r"\s+", "", delimiter)).strip()

        # កំណាត់ដែលគ្មានពាក្យអាចអានបាន មិនត្រូវផ្ញើទៅ TTS ទេ
        if re.search(r"[^\W_]", segment):
            segments.append((segment, pause))
        elif segments:
            previous, previous_pause = segments[-1]
            segments[-1] = (previous, max(previous_pause, pause))

    if segments:
        segments[-1] = (segments[-1][0], 0)

    return segments


# ===== ស្លាកផ្អាក [pause: 0.5s] =====
_PAUSE_TAG = re.compile(
    r"\[[^\S\n]*pause[^\S\n]*:[^\S\n]*([0-9០-៩]+(?:\.[0-9០-៩]+)?|\.[0-9០-៩]+)[^\S\n]*s[^\S\n]*\]",
    re.IGNORECASE,
)
# ស្លាកអ្នកនិយាយនៅដើមបន្ទាត់៖ [គ្រូ]: …  [Speaker A]: …  (មិនមែនស្លាក [pause: 1s] ទេ)
SPEAKER_TAG = re.compile(r"^[^\S\n]*\[([^\[\]\n]{1,30})\][^\S\n]*[:：៖][^\S\n]*", re.MULTILINE)


def speaker_name(raw: str) -> Optional[str]:
    """ឈ្មោះអ្នកនិយាយ (សម្អាតដកឃ្លា) ឬ None បើជាស្លាកផ្អាក"""
    name = " ".join(raw.split())
    return None if not name or re.match(r"pause\b", name, re.IGNORECASE) else name


MAX_TAG_PAUSE_MS = 10_000  # ស្លាកមួយ
MAX_TOTAL_TAG_PAUSE_MS = 60_000  # គ្រប់ស្លាកបូកគ្នា


def split_pause_tags(text: str) -> List[Tuple[str, int]]:
    """
    បំបែកអត្ថបទដើមតាមស្លាក [pause: Xs] → [(អត្ថបទ, ភាពស្ងាត់បន្ទាប់ពីវាជា ms), ...]
    អត្ថបទអាចទទេ (ឧ. ស្លាកនៅដើម ឬស្លាកពីរជាប់គ្នា)។ គ្មានស្លាក → [(text, 0)]
    """
    parts = _PAUSE_TAG.split(text)
    result: List[Tuple[str, int]] = []
    total = 0
    for i in range(0, len(parts), 2):
        pause = 0
        if i + 1 < len(parts):
            pause = round(float(parts[i + 1].translate(KHMER_DIGITS)) * 1000)
            if pause > MAX_TAG_PAUSE_MS:
                raise ValueError(f"ការផ្អាកមួយអាចវែងបំផុត {MAX_TAG_PAUSE_MS // 1000} វិនាទី។")
            total += pause
        result.append((parts[i].strip(), pause))
    if total > MAX_TOTAL_TAG_PAUSE_MS:
        raise ValueError(f"ការផ្អាកសរុបអាចវែងបំផុត {MAX_TOTAL_TAG_PAUSE_MS // 1000} វិនាទី។")
    return result


def normalize_keeping_pause_tags(
    text: str, engine: Optional[str] = None, custom_rules: Optional[List[Tuple[str, str]]] = None
) -> str:
    """សម្រាប់ការមើលជាមុន៖ normalize អត្ថបទ ប៉ុន្តែរក្សាស្លាក [pause: Xs] ឱ្យនៅដដែល។"""
    parts = _PAUSE_TAG.split(text)
    out = [
        f"[pause: {part.translate(KHMER_DIGITS)}s]"
        if i % 2
        else normalize_math_and_numbers(apply_custom_rules(part, custom_rules), engine)
        for i, part in enumerate(parts)
    ]
    return " ".join(p for p in out if p)


def split_text_chunks(text: str, max_chars: int = 800) -> List[str]:
    """
    កាត់អត្ថបទវែងៗជាកំណាត់តូចៗតាមសញ្ញាខណ្ឌ (។) ឬចុះបន្ទាត់
    ដើម្បីកុំឱ្យ TTS Engine គាំង ឬដាច់ពាក់កណ្តាលប្រយោគ។
    """
    cleaned = clean_khmer_text(text)
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]

    # បំបែកតាមចុះបន្ទាត់ ឬសញ្ញាខណ្ឌខ្មែរ (។) និងសញ្ញាសួរ/ឧទាន
    sentences = re.split(r"(?<=[។?!\n])\s*", cleaned)

    chunks: List[str] = []
    current_chunk = ""

    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue

        # ករណីប្រយោគតែមួយវែងលើស max_chars ត្រូវកាត់តាមចំនួនតួអក្សរ
        if len(sentence) > max_chars:
            if current_chunk:
                chunks.append(current_chunk.strip())
                current_chunk = ""
            for i in range(0, len(sentence), max_chars):
                chunks.append(sentence[i : i + max_chars].strip())
            continue

        if len(current_chunk) + len(sentence) + 1 <= max_chars:
            current_chunk = f"{current_chunk} {sentence}".strip()
        else:
            if current_chunk:
                chunks.append(current_chunk.strip())
            current_chunk = sentence

    if current_chunk:
        chunks.append(current_chunk.strip())

    return chunks
KHMER_DIGITS = str.maketrans("០១២៣៤៥៦៧៨៩", "0123456789")
UNITS = ["", "មួយ", "ពីរ", "បី", "បួន", "ប្រាំ", "ប្រាំមួយ", "ប្រាំពីរ", "ប្រាំបី", "ប្រាំបួន"]

def _number_to_khmer_under_1000(n: int) -> str:
    parts = []
    hundreds, rem = divmod(n, 100)
    if hundreds:
        parts.append(UNITS[hundreds] + "រយ")
    if rem >= 10:
        tens, ones = divmod(rem, 10)
        parts.append(KHMER_TENS[tens] + UNITS[ones])
    elif rem > 0:
        parts.append(UNITS[rem])
    return "".join(parts)

def number_to_khmer_words(num_str: str) -> str:
    clean = num_str.translate(KHMER_DIGITS).replace(",", "")
    if not clean.isdigit():
        return num_str
    n = int(clean)
    if n == 0:
        return "សូន្យ"
    scales = [
        (1_000_000_000, "ពាន់លាន"),
        (1_000_000, "លាន"),
        (1_000, "ពាន់"),
        (1, ""),
    ]
    out = []
    for value, label in scales:
        chunk, n = divmod(n, value)
        if chunk:
            out.append(_number_to_khmer_under_1000(chunk) + label)
    return " ".join(out)

from khmer_math_lexicon import (
    ANGLE_WORD,
    BINOMIAL_WORD,
    BOUND_FROM,
    BOUND_TO,
    CLASSROOM_EXPRESSIONS,
    COMBINATORICS_WORDS,
    CONJUGATE_WORD,
    CURRENCY_CENT,
    CURRENCY_DOLLAR,
    DERIVATIVE_PRIMES,
    FRACTION_WORD,
    FUNCTION_NAME_LETTERS,
    FUNCTION_OF,
    INTERVAL_CLOSED,
    INVERSE_FUNCTION_WORD,
    INVERSE_TRIG,
    INTERVAL_OPEN,
    INTERVAL_WORD,
    KHMER_ABBREVIATIONS,
    KHMER_TENS,
    LATEX_COMMANDS,
    LATEX_IGNORED_COMMANDS,
    LATEX_NUMBER_SETS,
    LATEX_OPERATOR_NAMES,
    LOG_BASE,
    MATH_LETTER_SOUNDS,
    MOEYS_MATH_FUNCTIONS,
    MOEYS_MATH_SYMBOLS,
    MOEYS_NUMBER_SETS,
    MOEYS_UNITS,
    NTH_ROOT,
    PROSODY_CONNECTORS,
    SEGMENT_WORD,
    SET_WORD,
    STANDALONE_PRIMES,
    SUBSCRIPT_WORD,
)

RESERVED_WORDS = {
    "sin", "cos", "tan", "cot", "arcsin", "arccos", "arctan",
    "log", "ln", "lim", "exp", "det", "mod",
    "km", "dm", "cm", "mm", "kg", "mg",
    "dx", "dy", "dz", "dt", "vec", "ok",
    "sqrt", "max", "min",
    "lg", "sec", "csc", "sinh", "cosh", "arg",
}

# អក្សរឡាតាំងមួយតួឯកឯង (អថេរគណិត) ដែលមិនជាប់នឹងអក្សរឡាតាំងផ្សេង ឬអក្សរកាត់ភាសាអង់គ្លេស (I'm, don't)
_SINGLE_LETTER = re.compile(r"(?<![A-Za-z'’])[A-Za-z](?![A-Za-z]|['’][A-Za-z])")

# ឈ្មោះអនុគមន៍មួយអក្សរ + សញ្ញាភ្លឺ (ស្រេចចិត្ត) + ( អាគុយម៉ង់ ដែលគ្មានអក្សរខ្មែរ )
_FUNCTION_CALL = re.compile(
    rf"(?<![A-Za-z'’])([{FUNCTION_NAME_LETTERS}])('{{0,3}}|’{{0,3}}|′|″|‴)\(([^()\nក-៿]+)\)"
)

# ស្លាកធរណីមាត្រ ឧ. △ABC, ∠ABC (ត្រូវអានជាអក្សរម្តងមួយៗ)
_GEOMETRY_LABEL = re.compile(r"([△∠])[^\S\n]*([A-Za-z]{2,4})\b")


def _letter_sound(ch: str) -> str:
    return MATH_LETTER_SOUNDS.get(ch.lower(), ch)


def _single_letter_to_khmer(match) -> str:
    return f" {_letter_sound(match.group(0))} "


def _geometry_label_to_khmer(match) -> str:
    label = match.group(2)
    if label.lower() in RESERVED_WORDS:
        return match.group(0)
    return f"{match.group(1)} " + " ".join(_letter_sound(ch) for ch in label) + " "


def _function_call_to_khmer(match) -> str:
    """f(a) → 'អែហ្វ នៃ a', f'(a) → 'អែហ្វ ព្រីម នៃ a' (អាគុយម៉ង់ត្រូវបានបកប្រែបន្តដោយជំហានក្រោយ)។"""
    name, primes, arg = match.group(1), match.group(2), match.group(3)
    prime_count = 2 if primes == "″" else 3 if primes == "‴" else len(primes)
    parts = [_letter_sound(name)]
    if prime_count:
        parts.append(DERIVATIVE_PRIMES[prime_count])
    parts.append(FUNCTION_OF)
    return f" {' '.join(parts)} {arg} "

def _decimal_to_khmer(match) -> str:
    whole, frac = match.group(1), match.group(2)
    whole_words = number_to_khmer_words(whole)
    # សូន្យនៅខាងមុខត្រូវអានម្តងមួយខ្ទង់ (12.05 មិនមែន 12.5)
    if len(frac) <= 2 and frac.translate(KHMER_DIGITS)[0] != "0":
        frac_words = number_to_khmer_words(frac)
    else:
        frac_words = " ".join(number_to_khmer_words(d) for d in frac)
    return f" {whole_words} ក្បៀស {frac_words} "

# ពាក្យខ្មែរដែល TTS អានខុស → ការសរសេរដែលអានត្រូវ (បន្ថែមពាក្យថ្មីនៅទីនេះ)
# ពាក្យវែង/ជាក់លាក់ដាក់មុន ព្រោះប្រើតាមលំដាប់ប្រវែងពីវែងទៅខ្លី
KHMER_PRONUNCIATION_FIXES = {
    "ឧបមា": "អ៊ុបប៉ៈម៉ា",
}


# ម៉ាស៊ីនដែលមិនត្រូវប្រើ KHMER_PRONUNCIATION_FIXES (ការកែទាំងនោះសម្រាប់ edge-tts)
# Gemini អានពាក្យដើមបានត្រឹមត្រូវ ដូច្នេះទុកការសរសេរដើម
PRONUNCIATION_FIXES_SKIP_ENGINES = {"gemini"}


def apply_pronunciation_fixes(text: str, engine: Optional[str] = None) -> str:
    if engine in PRONUNCIATION_FIXES_SKIP_ENGINES:
        return text
    for word in sorted(KHMER_PRONUNCIATION_FIXES, key=len, reverse=True):
        text = text.replace(word, KHMER_PRONUNCIATION_FIXES[word])
    return text


# ===== LaTeX → អត្ថបទគណិតធម្មតា =====
# $$...$$, \[...\] អាចមានច្រើនបន្ទាត់ ចំណែក $...$, \(...\) នៅក្នុងបន្ទាត់តែមួយ
_MATH_SPAN = re.compile(
    r"\$\$(.+?)\$\$|\\\[(.+?)\\\]|\\\((.+?)\\\)|(?<!\\)\$(?=\S)([^$\n]+?)(?<=[^\s\\])\$(?!\d)",
    re.DOTALL,
)
# ===== រូបិយប័ណ្ណ ($5, $12.50, $1,200) =====
# ត្រូវបំប្លែងមុន _MATH_SPAN ដើម្បីកុំឱ្យតម្លៃពីរក្នុងប្រយោគតែមួយ ក្លាយជាប្លុក $...$
_CURRENCY = re.compile(
    r"(?<![\\$])\$"
    r"([0-9០-៩]{1,3}(?:,[0-9០-៩]{3})+|[0-9០-៩]+)(?:\.([0-9០-៩]+))?"
    r"(?![0-9០-៩]|[.,][0-9០-៩])"  # ត្រូវយកលេខទាំងមូល
    r"(?![A-Za-z$^_{\\])"  # $5x$, $5$, $2^n$ ជាគណិតវិទ្យា
    rf"(?:[^\S\n]*{CURRENCY_DOLLAR})?"  # កុំអាន "ដុល្លារ" ពីរដង
)
# អ្វីដែលបន្ទាប់ពីលេខ ហើយអាចជាកន្សោមគណិត៖ សញ្ញាប្រមាណវិធី អថេរមួយអក្សរ ឬបញ្ជីលេខ
_MATH_CONTINUATION = re.compile(
    r"[^\S\n]*(?:[-+*/=<>|()\[\]!%^_\\×÷±≤≥≠−]|[A-Za-z](?![A-Za-z])|[,;][^\S\n]*[0-9])"
)
# មាន $ បិទនៅបន្ទាត់ដដែល ដោយគ្មានអក្សរខ្មែរនៅចន្លោះ (លើកលែងក្នុង \text{})
_CLOSING_DOLLAR = re.compile(r"(?:\\text\w*\{[^{}]*\}|[^$\nក-៿])*?(?<![\s\\])\$(?![0-9០-៩])")


def _currency_to_khmer(match) -> str:
    text, end = match.string, match.end()
    # $5 + 3 = 8$ ជាគណិតវិទ្យា ប៉ុន្តែ $5 = 20000 រៀល ជាតម្លៃ
    if _MATH_CONTINUATION.match(text, end) and _CLOSING_DOLLAR.match(text, end):
        return match.group(0)
    whole, frac = match.group(1).replace(",", ""), match.group(2)
    if frac and len(frac) > 2:  # $1.999 → ទសភាគធម្មតា
        amount = _decimal_to_khmer(re.match(r"(.+)\.(.+)", f"{whole}.{frac}")).strip()
        return f" {amount} {CURRENCY_DOLLAR} "
    # $14.50 → "ដប់បួន ដុល្លារ ហាសិប សេន" (ដូច auto_normalize)
    cents = int(frac.translate(KHMER_DIGITS).ljust(2, "0")) if frac else 0
    out = f" {number_to_khmer_words(whole)} {CURRENCY_DOLLAR} "
    return out + (f"{number_to_khmer_words(str(cents))} {CURRENCY_CENT} " if cents else "")


def math_spans(text: str) -> List[Tuple[int, int]]:
    """ទីតាំងប្លុកគណិតវិទ្យា (មិនរាប់តម្លៃជាដុល្លារ ដូចជា $5)"""
    # ប្តូរ $ របស់រូបិយប័ណ្ណជាតួផ្សេង (ប្រវែងដដែល) ដើម្បីកុំឱ្យផ្គូជាប្លុក $...$
    masked = _CURRENCY.sub(
        lambda m: m.group(0) if _currency_to_khmer(m) == m.group(0) else "¤" + m.group(0)[1:],
        text,
    )
    return [m.span() for m in _MATH_SPAN.finditer(masked)]


# ===== វចនានុក្រមបញ្ចេញសំឡេងរបស់អ្នកប្រើ =====
MAX_TEXT_AFTER_RULES = 20_000


def _rule_pattern(find: str) -> str:
    """ពាក្យឡាតាំង/លេខ ត្រូវផ្គូទាំងពាក្យ (cos មិនប៉ះ cost, arccos ឬពាក្យបញ្ជា \\cos)"""
    pattern = re.escape(find)
    if re.match(r"[A-Za-z]", find):
        pattern = r"(?<![A-Za-z\\])" + pattern
    elif re.match(r"[0-9០-៩]", find):
        pattern = r"(?<![0-9០-៩])" + pattern
    if re.search(r"[A-Za-z]$", find):
        pattern += r"(?![A-Za-z])"
    elif re.search(r"[0-9០-៩]$", find):
        pattern += r"(?![0-9០-៩])"
    return pattern


def apply_custom_rules(text: str, rules: Optional[List[Tuple[str, str]]] = None) -> str:
    """
    ជំនួសពាក្យតាមច្បាប់ [(ពាក្យដើម, ការអាន), ...] មុនការ normalize ដោយមិនប៉ះប្លុកគណិតវិទ្យា $...$។
    ពាក្យវែងឈ្នះមុន ហើយលទ្ធផលមិនត្រូវបានជំនួសម្តងទៀតដោយច្បាប់ផ្សេង។
    """
    unique = {find.strip().lower(): (find.strip(), spoken.strip()) for find, spoken in rules or [] if find.strip()}
    if not unique:
        return text
    ordered = sorted(unique.values(), key=lambda r: len(r[0]), reverse=True)
    pattern = re.compile("|".join(f"({_rule_pattern(find)})" for find, _ in ordered), re.IGNORECASE)

    def replace(match) -> str:
        find, spoken = ordered[match.lastindex - 1]
        # ពាក្យឡាតាំងត្រូវមានដកឃ្លា ដើម្បីកុំឱ្យជាប់នឹងអថេរក្បែរនោះ
        return f" {spoken} " if re.search(r"[A-Za-z]", find) else spoken

    parts, last = [], 0
    for start, end in math_spans(text):
        parts += [pattern.sub(replace, text[last:start]), text[start:end]]
        last = end
    parts.append(pattern.sub(replace, text[last:]))
    out = "".join(parts)
    if len(out) > MAX_TEXT_AFTER_RULES:
        raise ValueError("អត្ថបទវែងពេកបន្ទាប់ពីប្រើវចនានុក្រមបញ្ចេញសំឡេង។")
    return re.sub(r"[^\S\n]+", " ", out).strip()


# ចន្លោះ [a, b], [a, b), (a, b]
_INTERVAL = re.compile(r"([\[(])\s*([^\[\](),;]+?)\s*[,;]\s*([^\[\](),;]+?)\s*([\])])")


def _interval_to_text(match) -> str:
    left, start, end, right = match.groups()
    # (a, b) អាចជាកូអរដោនេ ដូច្នេះចាត់ទុកជាចន្លោះលុះត្រាតែមាន [ ] ឬ ∞
    if left == "(" and right == ")" and "∞" not in start + end:
        return match.group(0)
    opening = INTERVAL_CLOSED if left == "[" else INTERVAL_OPEN
    closing = INTERVAL_CLOSED if right == "]" else INTERVAL_OPEN
    return f" {INTERVAL_WORD} {opening} {start} , {closing} {end} "


# អាគុយម៉ង់ក្នុង {} (អនុញ្ញាតឱ្យមាន {} ត្រួតគ្នា ដោយបំប្លែងពីក្នុងមកក្រៅ)
_GROUP = r"\{([^{}]*)\}"
# អាគុយម៉ង់៖ {…} ឬ ពាក្យបញ្ជាមួយ ឬ តួអក្សរមួយ
_ARG = rf"\s*(?:{_GROUP}|(\\[A-Za-z]+|[^\s{{}}\\]))"


def _arg(match, index: int) -> str:
    """យកតម្លៃអាគុយម៉ង់ពី _ARG (ក្រុម index ឬ index+1)។"""
    value = match.group(index)
    return (value if value is not None else match.group(index + 1) or "").strip()


def _wrap(term: str) -> str:
    """ដាក់វង់ក្រចកលើកន្សោមដែលមានច្រើនតួ ដើម្បីឱ្យឮការដាក់ក្រុម។"""
    return term if re.fullmatch(r"\\?[\w.]+|d[xyzt]", term) else f"({term})"


def _frac_to_text(match) -> str:
    return f" {_wrap(_arg(match, 1))}/{_wrap(_arg(match, 3))} "


def _root_to_text(match) -> str:
    degree, body = (match.group(1) or "").strip(), _arg(match, 2)
    if degree in ("", "2"):
        return f" √{_wrap(body)} "
    if degree == "3":
        return f" ∛{_wrap(body)} "
    return f" {NTH_ROOT} {degree} {FUNCTION_OF} {_wrap(body)} "


def _superscript_to_text(match) -> str:
    body = match.group(1).strip()
    if re.fullmatch(r"[0-9០-៩]+|[A-Za-z]", body):
        return f"^{body} "
    # \x01 \x02 ការពារ {} របស់ស្វ័យគុណ មិនឱ្យត្រូវលុប
    return f"^\x01{body}\x02 "


def _command_to_text(match) -> str:
    name = match.group(1)
    if name in LATEX_IGNORED_COMMANDS:
        return " "
    return f" {LATEX_COMMANDS.get(name, name)} "


# សន្ទស្សន៍របស់អថេរមួយអក្សរ ឬអក្សរក្រិក (មិនរាប់ lim_{…}, \\sum_{…}, \\int_{…}, \\log_{…})
_VARIABLE_SUBSCRIPT = re.compile(
    r"((?<![A-Za-z\\])[A-Za-z]|\\(?:alpha|beta|gamma|theta|lambda|mu|sigma|omega|phi|varphi))"
    r"_\s*\{([^{}]*)\}"
)


def _subscript_to_text(match) -> str:
    base, index = match.group(1), match.group(2).strip()
    # សន្ទស្សន៍មួយតួ (u_{n}) អានដូច u_n
    if len(index) <= 1:
        return match.group(0)
    return f"{base} {SUBSCRIPT_WORD} {index} "


def _spell(letters: str) -> str:
    """អក្សរឡាតាំងច្រើនតួ (AB, ABC) → អានម្តងមួយតួ (អា បេ សេ)"""
    return " ".join(_letter_sound(ch) for ch in letters if ch.isalpha())


# ===== អនុគមន៍ច្រាស និងដេរីវេឈរតែឯង (ត្រូវធ្វើមុន ^{...} ទូទៅ) =====
_INVERSE_EXP = r"\^\s*(?:\{\s*[-−]\s*1\s*\}|[-−]1(?![0-9០-៩]))"
_INVERSE_FUNC = re.compile(r"(?<![A-Za-z\\'’])([fgh])\s*" + _INVERSE_EXP + r"(?:\s*\(([^()\n]*)\))?")
_INVERSE_TRIG_RE = re.compile(r"(?<![A-Za-z])\\?(sin|cos|tan)\s*" + _INVERSE_EXP)
_STANDALONE_PRIME = re.compile(r"(?<![A-Za-z'’\\])y(['’′]{1,3}|[″‴])(?![A-Za-z'’])")


def _inverse_func_to_text(match) -> str:
    name, arg = match.group(1), match.group(2)
    tail = f" {FUNCTION_OF} {arg.strip()}" if arg and arg.strip() else ""
    return f" {INVERSE_FUNCTION_WORD} {FUNCTION_OF} {name}{tail} "


def _standalone_prime_to_khmer(match) -> str:
    marks = match.group(1)
    count = 2 if marks == "″" else 3 if marks == "‴" else len(marks)
    return f" {_letter_sound('y')} {STANDALONE_PRIMES[count]} "


def apply_inverse_notation(text: str) -> str:
    """f^{-1}(x) → "អនុគមន៍ច្រាស នៃ f នៃ x", sin^{-1} → arcsin, y'/y'' → "អ៊ីក្រិក ព្រីម/សឺកុង"។"""
    out = _INVERSE_TRIG_RE.sub(lambda m: f" {INVERSE_TRIG[m.group(1)]} ", text)
    out = _INVERSE_FUNC.sub(_inverse_func_to_text, out)
    return _STANDALONE_PRIME.sub(_standalone_prime_to_khmer, out)


# ===== ផ្សំ/ចម្លាស់/ពែមុយតាស្យុង៖ C_n^k, A_n^k, P_n^k (អក្សរធំតែប៉ុណ្ណោះ ដើម្បីរក្សាស្លាកធរណីមាត្រ A, P, C) =====
_SA = r"(?:\{\s*([^{}]+?)\s*\}|([A-Za-z0-9]))"
_COMB_SUB_SUP = re.compile(r"(?<![A-Za-z\\])([CAP])\s*_\s*" + _SA + r"\s*\^\s*" + _SA)
_COMB_SUP_SUB = re.compile(r"(?<![A-Za-z\\])([CAP])\s*\^\s*" + _SA + r"\s*_\s*" + _SA)


def _combinatorics_to_text(match, sub_first: bool) -> str:
    first = match.group(2) or match.group(3)
    second = match.group(4) or match.group(5)
    n, k = (first, second) if sub_first else (second, first)
    return f" {COMBINATORICS_WORDS[match.group(1)]} {_wrap(n)} {_wrap(k)} "


def _combinatorics(text: str) -> str:
    out = _COMB_SUB_SUP.sub(lambda m: _combinatorics_to_text(m, True), text)
    return _COMB_SUP_SUB.sub(lambda m: _combinatorics_to_text(m, False), out)


# ===== \bar{z} (ឆ្លាស់កុំផ្លិច) · \overline{AB} (អង្កត់) · \widehat{ABC}, \hat{A} (មុំ) =====
def _decorated_letters(text: str) -> str:
    def conj(m):
        return f" {_letter_sound(m.group(1) or m.group(2))} {CONJUGATE_WORD} "

    out = re.sub(r"\\(?:overline|bar)(?![A-Za-z])\s*(?:\{\s*([a-z])\s*\}|([a-z])(?![A-Za-z]))", conj, text)
    out = re.sub(
        r"\\(?:overline|bar)(?![A-Za-z])\s*\{\s*([A-Z](?:\s*[A-Z])+)\s*\}",
        lambda m: f" {SEGMENT_WORD} {_spell(m.group(1))} ",
        out,
    )
    return re.sub(
        r"\\(?:widehat|hat)(?![A-Za-z])\s*\{\s*([A-Z](?:\s*[A-Z]){0,3})\s*\}",
        lambda m: f" {ANGLE_WORD} {_spell(m.group(1))} ",
        out,
    )


def _set_to_text(match) -> str:
    """\\{1,2,3\\} → "សំណុំ 1 , 2 , 3" (ក្បៀសជាសញ្ញាបំបែក មិនមែនទសភាគ)"""
    return f" {SET_WORD} " + re.sub(r"\s*,\s*", " , ", match.group(1)) + " "


def _latex_to_text(src: str) -> str:
    """បំប្លែងពាក្យបញ្ជា LaTeX ទៅជាសញ្ញាគណិតធម្មតា ដែលជំហានបន្ទាប់អានជាខ្មែរបាន។"""
    out = src.replace("\\$", " ").replace("{,}", ",")
    out = apply_inverse_notation(out)
    out = _combinatorics(out)
    out = _decorated_letters(out)
    out = re.sub(
        r"\\(?:mathrm|operatorname)\s*\{\s*(Re|Im|arg)\s*\}",
        lambda m: f" {LATEX_OPERATOR_NAMES[m.group(1)]} ",
        out,
    )
    out = _VARIABLE_SUBSCRIPT.sub(_subscript_to_text, out)
    out = re.sub(r"\\(?:begin|end)\s*\{[^{}]*\}(?:\{[^{}]*\})?", " ", out)
    out = re.sub(r"\\\\(?:\[[^\]]*\])?", "\n", out)  # \\ = ចុះបន្ទាត់
    out = re.sub(r"\\(?:left|right)\s*\.", " ", out)
    out = re.sub(r"\\\{(.*?)\\\}", _set_to_text, out)  # \{ … \} = សំណុំ
    out = re.sub(r"\\[{}]", " ", out)
    out = out.replace("\\%", "%").replace("\\|", "|")
    out = re.sub(r"\\[,;:! ]|~|&", " ", out)
    out = re.sub(r"\^\s*(?:\{\s*\\circ\s*\}|\\circ(?![A-Za-z]))", "°", out)
    out = re.sub(r"\\not\s*\\subset", "⊄", out)
    out = re.sub(r"([+\-−])\s*\\infty(?![A-Za-z])", r"\1∞", out)  # +∞, -∞ ត្រូវនៅជាប់គ្នា
    out = re.sub(
        r"\\mathbb\s*\{?\s*([RNZQC])\s*\}?",
        lambda m: f" {LATEX_NUMBER_SETS[m.group(1)]} ",
        out,
    )

    # អាគុយម៉ង់ត្រួតគ្នា (ឧ. ប្រភាគក្នុងឫស) ត្រូវបំប្លែងម្តងមួយស្រទាប់ រហូតដល់លែងមានការផ្លាស់ប្តូរ
    previous = None
    while previous != out:
        previous = out
        out = re.sub(
            r"\\(?:text|textbf|textit|mathrm|mathbf|mathit|operatorname|boxed|overline|bar|widehat|hat)\s*" + _GROUP,
            r" \1 ",
            out,
        )
        out = re.sub(r"\\(?:vec|overrightarrow)\s*" + _GROUP, r" vec(\1) ", out)
        out = re.sub(
            r"\\[dt]?binom(?![A-Za-z])" + _ARG + _ARG,
            lambda m: f" {BINOMIAL_WORD} {_wrap(_arg(m, 1))} {_wrap(_arg(m, 3))} ",
            out,
        )
        out = re.sub(r"\^\s*" + _GROUP, _superscript_to_text, out)
        out = re.sub(r"_\s*\{([^{}]*)\}(?=\s*[\^_])", lambda m: f"_\x03{m.group(1)}\x04", out)
        out = re.sub(r"\\[dtc]?frac(?![A-Za-z])" + _ARG + _ARG, _frac_to_text, out)
        out = re.sub(r"\\sqrt(?![A-Za-z])\s*(?:\[([^\]]*)\])?" + _ARG, _root_to_text, out)
        out = out.replace("\x03", "{").replace("\x04", "}")

    bound = r"\s*(?:\{([^{}]*)\}|\x01([^\x02]*)\x02|(\\[A-Za-z]+|\w))"
    out = re.sub(
        r"\\(int|sum|prod)(?:\\limits)?\s*_" + _ARG + r"\s*\^" + bound,
        lambda m: (
            f" \\{m.group(1)} {BOUND_FROM} {_arg(m, 2)} {BOUND_TO} "
            f"{next(g for g in m.group(4, 5, 6) if g is not None)} "
        ),
        out,
    )
    out = re.sub(r"\\log\s*_" + _ARG, lambda m: f" log {LOG_BASE} {_arg(m, 1)} ", out)
    out = re.sub(r"\\([A-Za-z]+)", _command_to_text, out)
    return out


# អក្សរជាប់គ្នាក្នុងកន្សោមគណិត (4ac) គឺជាអថេរដាច់ពីគ្នា។ ក្រុមទី ១ គឺអ្វីដែលមិនត្រូវបំបែក
_ADJACENT_VARIABLES = re.compile(
    r"(\\(?:text\w*|mathrm|operatorname|begin|end|vec|overrightarrow|overline|bar|widehat|hat)\s*\{[^{}]*\}|\\[A-Za-z]+)"
    r"|(?<![A-Za-z])([A-Za-z]{2,3})(?![A-Za-z])"
)


def _split_variables(match) -> str:
    word = match.group(2)
    if word is None or word.lower() in RESERVED_WORDS:
        return match.group(0)
    return " ".join(re.findall(r"d[xyzt]|[A-Za-z]", word))


def _math_span_to_text(match) -> str:
    body = next(g for g in match.groups() if g is not None)
    body = _ADJACENT_VARIABLES.sub(_split_variables, " ".join(body.split()))
    body = _latex_to_text(body)
    body = _INTERVAL.sub(_interval_to_text, body)
    # ក្នុងកន្សោមគណិត៖ សន្ទស្សន៍ x_1 អានជា "x 1" ហើយ {} មិនត្រូវអាន
    body = re.sub(r"[_{}]", " ", body)
    return f" {body} "


def strip_latex(text: str) -> str:
    """
    លុបសញ្ញា $...$, $$...$$, \\(...\\), \\[...\\] ហើយបំប្លែង LaTeX ជាអត្ថបទគណិតធម្មតា។
    តម្លៃជាដុល្លារ ($5) ត្រូវបំប្លែងជាពាក្យមុនគេ ហើយសញ្ញា $ ដែលនៅសល់ត្រូវបានលុប។
    """
    out = _CURRENCY.sub(_currency_to_khmer, text)
    out = _MATH_SPAN.sub(_math_span_to_text, out)
    if "\\" in out:  # LaTeX ដែលសរសេរដោយគ្មានសញ្ញា $
        out = _latex_to_text(out)
    out = out.replace("$", " ").replace("＄", " ")
    return out.replace("\x01", "{").replace("\x02", "}")


def normalize_math_and_numbers(text: str, engine: Optional[str] = None) -> str:
    out = text.replace("\r\n", "\n").replace("\r", "\n")
    out = strip_latex(out)
    out = apply_inverse_notation(out)
    out = apply_pronunciation_fixes(out, engine)

    for abbr, full in KHMER_ABBREVIATIONS:
        out = out.replace(abbr, full)

    for expr, spoken in CLASSROOM_EXPRESSIONS:
        out = out.replace(expr, spoken)

    out = re.sub(
        r"((?:ថ្នាក់ទី|ទី|ជំពូកទី|មេរៀនទី|លំហាត់ទី)\s*[០-៩0-9]+)[^\S\n]*[-–−][^\S\n]*([០-៩0-9]+)",
        r"\1 ដល់ \2",
        out,
    )

    # សញ្ញាវាយផ្ទាល់ក្នុង ASCII → សញ្ញាគណិតវិទ្យា (ត្រូវធ្វើមុនសញ្ញា "-" ត្រូវបានអានជា "ដក")
    out = out.replace("->", "→").replace("=>", "⇒").replace("<=", "≤").replace(">=", "≥")

    # ញែកលេខពីអក្សរ (2x → 2 x) មុនដំណើរការអនុគមន៍ និងឯកតា
    out = re.sub(r"([០-៩0-9])([A-Za-z])", r"\1 \2", out)
    out = re.sub(r"([A-Za-z])([០-៩0-9])", r"\1 \2", out)

    out = re.sub(
        r"\bvec\s*\(\s*([A-Za-z]+)\s*\)",
        lambda m: f" វ៉ិចទ័រ {_spell(m.group(1))} ",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(r"\bP\s*\(\s*([A-Z])\s*\)", r" ប្រូបាប៊ីលីតេនៃ \1 ", out)
    # អនុគមន៍ទូទៅ f(a), g(x), h(t), P(x), u(n) និងដេរីវេ f'(a), f''(x)
    out = _FUNCTION_CALL.sub(_function_call_to_khmer, out)

    out = re.sub(r"([០-៩0-9A-Za-z])!", r"\1 ហ្វាក់តូរីយ៉ែល ", out)
    out = re.sub(r"\|([^|]+)\|", r" តម្លៃដាច់ខាតនៃ \1 ", out)

    out = re.sub(
        r"\bd([xyzt])[^\S\n]*/[^\S\n]*d([xyzt])\b",
        lambda m: f" ដេ {_letter_sound(m.group(1))} {FRACTION_WORD} ដេ {_letter_sound(m.group(2))} ",
        out,
    )
    out = re.sub(r"\bd([xyzt])\b", lambda m: f" ដេ {_letter_sound(m.group(1))} ", out)

    for unit, kh_unit in MOEYS_UNITS:
        out = re.sub(rf"(?<=[០-៩0-9\s]){re.escape(unit)}\b", kh_unit, out)

    for sym, word in MOEYS_NUMBER_SETS:
        out = out.replace(sym, word)

    # សញ្ញាក្បៀសបំបែកខ្ទង់ពាន់ (1,000 / 25,000) ជាចំនួនគត់ មិនមែនទសភាគ ហើយ 3,5 នៅតែជាទសភាគ
    out = re.sub(
        r"(?<![០-៩0-9.,])[០-៩0-9]{1,3}(?:,[០-៩0-9]{3})+(?![០-៩0-9]|,[០-៩0-9])",
        lambda m: m.group(0).replace(",", ""),
        out,
    )
    out = re.sub(r"([០-៩0-9]+)[.,]([០-៩0-9]+)", _decimal_to_khmer, out)
    # ប្រភាគ៖ 1/2 → "មួយ លើ ពីរ", a/b → "អា លើ បេ"
    # ប្រសិនបើភាគយក ឬភាគបែងមានវង់ក្រចក ត្រូវដាក់ក្បៀសដើម្បីឱ្យឮការដាក់ក្រុម៖ (x-1)/(x+1)
    out = re.sub(
        r"(?<=\))[^\S\n]*/[^\S\n]*|[^\S\n]*/[^\S\n]*(?=\()",
        f" , {FRACTION_WORD} , ",
        out,
    )
    out = out.replace("/", f" {FRACTION_WORD} ")

    out = re.sub(r"\^2(?![0-9០-៩])", " ការ៉េ ", out)
    out = re.sub(r"\^3(?![0-9០-៩])", " គីប ", out)
    out = re.sub(
        r"\^([០-៩0-9]+)",
        lambda m: f" ស្វ័យគុណ {number_to_khmer_words(m.group(1))} ",
        out,
    )
    out = re.sub(r"\^\{([^{}\n]*)\}", r" ស្វ័យគុណ \1 ", out)
    out = re.sub(r"\^([A-Za-z])", r" ស្វ័យគុណ \1 ", out)

    out = _GEOMETRY_LABEL.sub(_geometry_label_to_khmer, out)
    for token, word in MOEYS_MATH_FUNCTIONS:
        out = re.sub(rf"\b{re.escape(token)}\b", word, out, flags=re.IGNORECASE)
    for sym, word in MOEYS_MATH_SYMBOLS:
        out = out.replace(sym, word)
    out = re.sub(r"[^\S\n]*[-–−][^\S\n]*", " ដក ", out)

    out = re.sub(
        r"[០-៩0-9]+(?:,[០-៩0-9]{3})*",
        lambda m: f" {number_to_khmer_words(m.group(0))} ",
        out,
    )

    # អថេរគណិតវិទ្យាមួយអក្សរ (x, a, n ...) ប៉ុណ្ណោះ។ ពាក្យអង់គ្លេសច្រើនអក្សរ (Studio, AI, TTS) ត្រូវរក្សាដដែល
    out = _SINGLE_LETTER.sub(_single_letter_to_khmer, out)

    out = out.replace("...", ", ... ")
    for connector in PROSODY_CONNECTORS:
        out = out.replace(connector, f", {connector}")
    out = out.replace("៖", "៖ ")
    out = out.replace("។", "។ ")

    # បង្រួមដកឃ្លា ប៉ុន្តែរក្សាការចុះបន្ទាត់ (\n) និងកថាខណ្ឌ (\n\n)
    out = re.sub(r"[^\S\n]+", " ", out)
    out = re.sub(r" ?\n ?", "\n", out)
    out = re.sub(r"(?m)^[ ,]+", "", out)
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out.strip()
