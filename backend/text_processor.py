import re
from typing import List


def clean_khmer_text(text: str) -> str:
    """សម្អាតអត្ថបទខ្មែរ លុបតួអក្សរសំរាម និងរៀបចំដកឃ្លាឱ្យស្អាត។"""
    if not text:
        return ""
    # លុបតួអក្សរត្រួតពិនិត្យដែលមើលមិនឃើញ (លើកលែងតែ \n និង \t)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    # បង្រួមចន្លោះដកឃ្លាច្រើនឱ្យនៅសល់តែមួយ
    text = re.sub(r"[ \t]+", " ", text)
    # បង្រួមការចុះបន្ទាត់ច្រើនជួរឱ្យនៅសល់ត្រឹម ១ ជួរ
    text = re.sub(r"\n{2,}", "\n", text)
    return text.strip()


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

MATH_SYMBOLS = [
    ("≠", " មិនស្មើ "),
    ("≤", " តូចជាងឬស្មើ "),
    ("≥", " ធំជាងឬស្មើ "),
    ("=", " ស្មើ "),
    ("+", " បូក "),
    ("−", " ដក "),
    ("–", " ដក "),
    ("-", " ដក "),
    ("×", " គុណ "),
    ("*", " គុណ "),
    ("÷", " ចែក "),
    ("/", " លើ "),
]

def _number_to_khmer_under_1000(n: int) -> str:
    parts = []
    hundreds, rem = divmod(n, 100)
    if hundreds:
        parts.append(UNITS[hundreds] + "រយ")
    if rem >= 10:
        tens, ones = divmod(rem, 10)
        if tens == 1:
            parts.append("ដប់" + UNITS[ones])
        elif tens == 2:
            parts.append("ម្ភៃ" + UNITS[ones])
        else:
            parts.append(UNITS[tens] + "សិប" + UNITS[ones])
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

EXTRA_MATH_SYMBOLS = [
    ("⇔", " សមមូលនឹង "),
    ("⇒", " នាំឱ្យ "),
    ("→", " ឆ្ពោះទៅរក "),
    ("≠", " មិនស្មើ "),
    ("≤", " តូចជាងឬស្មើ "),
    ("≥", " ធំជាងឬស្មើ "),
    ("≈", " ប្រហែលស្មើ "),
    ("±", " បូកឬដក "),
    ("∞", " អនន្ត "),
    ("√", " ឫសការ៉េ "),
    ("π", " ផៃ "),
    ("Δ", " ដែលតា "),
    ("∫", " អាំងតេក្រាល "),
    ("∑", " ផលបូកស៊ីម៉ា "),
    ("∉", " មិនមែនជាធាតុនៃ "),
    ("∈", " ជាធាតុនៃ "),
    ("⊂", " ជាសំណុំប្រភាគរងនៃ "),
    ("∪", " ប្រជុំ "),
    ("∩", " ប្រសព្វ "),
    ("°", " ដឺក្រេ "),
    ("%", " ភាគរយ "),
    ("=", " ស្មើ "),
    ("+", " បូក "),
    ("−", " ដក "),
    ("–", " ដក "),
    ("-", " ដក "),
    ("×", " គុណ "),
    ("*", " គុណ "),
    ("÷", " ចែក "),
]

MATH_FUNCTIONS = [
    ("lim", " លីមីត "),
    ("sin", " ស៊ីន "),
    ("cos", " កូស "),
    ("tan", " តង់សង់ "),
    ("log", " ឡូការីត "),
    ("ln", " ឡូការីតនេពែ "),
]

EXTRA_MATH_SYMBOLS = [
    ("⇔", " សមមូលនឹង "),
    ("⇒", " នាំឱ្យ "),
    ("→", " ឆ្ពោះទៅរក "),
    ("≠", " មិនស្មើ "),
    ("≤", " តូចជាងឬស្មើ "),
    ("≥", " ធំជាងឬស្មើ "),
    ("≈", " ប្រហែលស្មើ "),
    ("±", " បូកឬដក "),
    ("∞", " អនន្ត "),
    ("√", " ឫសការ៉េ "),
    ("π", " ផៃ "),
    ("Δ", " ដែលតា "),
    ("∫", " អាំងតេក្រាល "),
    ("∑", " ផលបូកស៊ីម៉ា "),
    ("∉", " មិនមែនជាធាតុនៃ "),
    ("∈", " ជាធាតុនៃ "),
    ("⊂", " ជាសំណុំប្រភាគរងនៃ "),
    ("∪", " ប្រជុំ "),
    ("∩", " ប្រសព្វ "),
    ("°", " ដឺក្រេ "),
    ("%", " ភាគរយ "),
    ("=", " ស្មើ "),
    ("+", " បូក "),
    ("×", " គុណ "),
    ("*", " គុណ "),
    ("÷", " ចែក "),
]

MATH_FUNCTIONS = [
    ("lim", " លីមីត "),
    ("sin", " ស៊ីន "),
    ("cos", " កូស "),
    ("tan", " តង់សង់ "),
    ("log", " ឡូការីត "),
    ("ln", " ឡូការីតនេពែ "),
]

LETTER_SOUNDS = {
    "A": "អេ",
    "B": "ប៊ី",
    "C": "ស៊ី",
    "D": "ឌី",
    "E": "អ៊ី",
    "F": "អេហ្វ",
    "G": "ជី",
    "H": "អេច",
    "I": "អាយ",
    "J": "ជេ",
    "K": "ខេ",
}

def _spell_letters(match) -> str:
    word = match.group(0)
    # កុំប៉ះពាល់ពាក្យមុខងារគណិតវិទ្យាដូចជា sin, cos, tan, log, ln, lim
    if word.lower() in {"sin", "cos", "tan", "log", "ln", "lim"}:
        return word
    parts = [LETTER_SOUNDS.get(ch.upper(), ch.upper()) for ch in word]
    return " " + " ".join(parts) + " "

def normalize_math_and_numbers(text: str) -> str:
    import re
    out = text

    # ១. បំប្លែង "ថ្នាក់ទី ៧-១២" ឬ "ទី 7–12" ឱ្យអាន "ដល់" ជំនួស "ដក"
    out = re.sub(
        r"((?:ថ្នាក់ទី|ទី)\s*[០-៩0-9]+)\s*[-–−]\s*([០-៩0-9]+)",
        r"\1 ដល់ \2",
        out,
    )

    # ២. ដាក់ចន្លោះរវាងលេខ និងអក្សរឡាតាំង (ឧទាហរណ៍ 2x -> 2 x)
    out = re.sub(r"([០-៩0-9])([A-Za-z])", r"\1 \2", out)
    out = re.sub(r"([A-Za-z])([០-៩0-9])", r"\1 \2", out)

    # ៣. បំប្លែងប្រភាគ
    out = re.sub(
        r"([០-៩0-9]+)\s*/\s*([០-៩0-9]+)",
        lambda m: f" {number_to_khmer_words(m.group(1))} ភាគ {number_to_khmer_words(m.group(2))} ",
        out,
    )
    out = out.replace("/", " លើ ")

    # ៤. ស្វ័យគុណ
    out = re.sub(r"\^2(?![0-9០-៩])", " ការ៉េ ", out)
    out = re.sub(r"\^3(?![0-9០-៩])", " គូប ", out)
    out = re.sub(
        r"\^([០-៩0-9]+)",
        lambda m: f" ស្វ័យគុណ {number_to_khmer_words(m.group(1))} ",
        out,
    )

    # ៥. ពាក្យមុខងារគណិតវិទ្យា
    for token, word in MATH_FUNCTIONS:
        out = re.sub(rf"\b{re.escape(token)}\b", word, out, flags=re.IGNORECASE)

    # ៦. និមិត្តសញ្ញាគណិតវិទ្យា និងសញ្ញាដកធម្មតា
    for sym, word in EXTRA_MATH_SYMBOLS:
        out = out.replace(sym, word)
    out = re.sub(r"\s*[-–−]\s*", " ដក ", out)

    # ៧. បំប្លែងលេខទៅជាពាក្យខ្មែរ
    out = re.sub(
        r"[០-៩0-9]+(?:,[០-៩0-9]{3})*",
        lambda m: f" {number_to_khmer_words(m.group(0))} ",
        out,
    )

    # ៨. អថេរ x, y, z និងអក្សរ A-K (ទោល ឬជាប់គ្នាដូចជា ABC)
    out = re.sub(r"\bx\b", " អ៊ិច ", out)
    out = re.sub(r"\by\b", " អ៊ីក្រិច ", out)
    out = re.sub(r"\bz\b", " ហ្សេដ ", out)
    out = re.sub(r"\b[A-Ka-k]+\b", _spell_letters, out)

    return re.sub(r"\s+", " ", out).strip()
