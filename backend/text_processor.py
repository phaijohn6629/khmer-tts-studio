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
    ("→", " ខិតជិត "),
    ("≠", " ខុសពី "),
    ("≤", " តូចជាងឬស្មើ "),
    ("≥", " ធំជាងឬស្មើ "),
    ("<", " តូចជាង "),
    (">", " ធំជាង "),
    ("≈", " ប្រហែលស្មើ "),
    ("±", " បូកឬដក "),
    ("+∞", " បូកអនន្ត "),
    ("-∞", " ដកអនន្ត "),
    ("∞", " អនន្ត "),
    ("∛", " ឫសគូបនៃ "),
    ("√", " ឫសការ៉េនៃ "),
    ("π", " ផៃ "),
    ("Δ", " ដែលតា "),
    ("α", " អាល់ហ្វា "),
    ("β", " បេតា "),
    ("γ", " កាម៉ា "),
    ("θ", " តេតា "),
    ("λ", " ឡាំដា "),
    ("ω", " អូមេហ្គា "),
    ("φ", " ហ្វី "),
    ("∫", " អាំងតេក្រាល "),
    ("∑", " ផលបូកស៊ីម៉ា "),
    ("∉", " មិនមែនជាធាតុនៃ "),
    ("∈", " ជាធាតុនៃ "),
    ("⊂", " ជាសំណុំរងនៃ "),
    ("∪", " ប្រជុំ "),
    ("∩", " ប្រសព្វ "),
    ("⊥", " កែងនឹង "),
    ("∥", " ស្របនឹង "),
    ("≅", " ប៉ុនគ្នានឹង "),
    ("∠", " មុំ "),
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
    ("cot", " កូតង់សង់ "),
    ("log", " ឡូការីត "),
    ("ln", " ឡូការីតនេពែ "),
    ("exp", " អិចស្ប៉ូណង់ស្យែល "),
]

UNITS_MAP = [
    ("km^2", " គីឡូម៉ែត្រការ៉េ "),
    ("m^2", " ម៉ែត្រការ៉េ "),
    ("cm^2", " សង់ទីម៉ែត្រការ៉េ "),
    ("mm^2", " មីលីម៉ែត្រការ៉េ "),
    ("km^3", " គីឡូម៉ែត្រគូប "),
    ("m^3", " ម៉ែត្រគូប "),
    ("cm^3", " សង់ទីម៉ែត្រគូប "),
    ("mm^3", " មីលីម៉ែត្រគូប "),
    ("km", " គីឡូម៉ែត្រ "),
    ("cm", " សង់ទីម៉ែត្រ "),
    ("mm", " មីលីម៉ែត្រ "),
    ("kg", " គីឡូក្រាម "),
]

LETTER_SOUNDS = {
    "A": "អេ",
    "B": "ប៊ី",
    "C": "ស៊ី",
    "D": "ឌី",
    "E": "អ៊ី",
    "F": "អេហ្វ",
    "G": "ហ្សេ",
    "H": "អេច",
    "I": "អាយ",
    "J": "ជេ",
    "K": "ខេ",
    "L": "អែល",
    "M": "អឹម",
    "N": "អិន",
    "O": "អូ",
    "P": "ភី",
    "Q": "ឃ្យូ",
    "R": "អ៊ែរ",
    "S": "អេស",
    "T": "ធី",
    "U": "អ៊ុយ",
    "V": "វ៉េ",
    "W": "ឌុបប៊លវ៉េ",
    "X": "អ៊ិច",
    "Y": "អ៊ីក្រិច",
    "Z": "ហ្សេដ",
}

RESERVED_WORDS = {
    "sin", "cos", "tan", "cot", "log", "ln", "lim", "exp",
    "km", "cm", "mm", "kg", "dx", "dy", "dz", "dt",
}

def _spell_letters(match) -> str:
    word = match.group(0)
    if word.lower() in RESERVED_WORDS:
        return word
    parts = [LETTER_SOUNDS.get(ch.upper(), ch.upper()) for ch in word]
    return " " + " ".join(parts) + " "

def _decimal_to_khmer(match) -> str:
    whole, frac = match.group(1), match.group(2)
    whole_words = number_to_khmer_words(whole)
    # អានលេខក្រោយក្បៀសម្តងមួយខ្ទង់ បើលើសពី ២ ខ្ទង់ ឬអានជាចំនួនបើ ១–២ ខ្ទង់
    if len(frac) <= 2:
        frac_words = number_to_khmer_words(frac)
    else:
        frac_words = " ".join(number_to_khmer_words(d) for d in frac)
    return f" {whole_words} ក្បៀស {frac_words} "

def normalize_math_and_numbers(text: str) -> str:
    import re
    out = text

    # ១. ជួរកម្រិតថ្នាក់ / ជំពូក / លំហាត់ (ឧ. ថ្នាក់ទី 7-12, ទី ១–៥) -> "ដល់"
    out = re.sub(
        r"((?:ថ្នាក់ទី|ទី|ជំពូកទី|មេរៀនទី|លំហាត់ទី)\s*[០-៩0-9]+)\s*[-–−]\s*([០-៩0-9]+)",
        r"\1 ដល់ \2",
        out,
    )

    # ២. ទម្រង់អនុគមន៍ និងដេរីវេតាមបែបខ្មែរ៖ f(x), f'(x), f''(x), g(x)
    out = re.sub(r"\bf''\s*\(\s*x\s*\)", " អែហ្វ សឺកុង នៃ អ៊ិច ", out, flags=re.IGNORECASE)
    out = re.sub(r"\bf'\s*\(\s*x\s*\)", " អែហ្វ ព្រីម នៃ អ៊ិច ", out, flags=re.IGNORECASE)
    out = re.sub(r"\bf\s*\(\s*x\s*\)", " អែហ្វ នៃ អ៊ិច ", out, flags=re.IGNORECASE)
    out = re.sub(r"\bg'\s*\(\s*x\s*\)", " ហ្សេ ព្រីម នៃ អ៊ិច ", out, flags=re.IGNORECASE)
    out = re.sub(r"\bg\s*\(\s*x\s*\)", " ហ្សេ នៃ អ៊ិច ", out, flags=re.IGNORECASE)

    # ៣. តម្លៃដាច់ខាត |x| ឬ |...|
    out = re.sub(r"\|([^|]+)\|", r" តម្លៃដាច់ខាតនៃ \1 ", out)

    # ៤. ឌីផេរ៉ង់ស្យែលក្នុងអាំងតេក្រាល និងដេរីវេ
    out = re.sub(r"\bdy\s*/\s*dx\b", " ដេ អ៊ីក្រិច លើ ដេ អ៊ិច ", out)
    out = re.sub(r"\bdx\b", " ដេ អ៊ិច ", out)
    out = re.sub(r"\bdy\b", " ដេ អ៊ីក្រិច ", out)
    out = re.sub(r"\bdt\b", " ដេ តេ ", out)

    # ៥. ឯកតារង្វាស់ (km^2, cm^3, cm, km...)
    for unit, kh_unit in UNITS_MAP:
        out = re.sub(rf"(?<=[០-៩0-9\s]){re.escape(unit)}\b", kh_unit, out)

    # ៦. ដាក់ចន្លោះរវាងលេខ និងអក្សរឡាតាំង (ឧ. 2x -> 2 x)
    out = re.sub(r"([០-៩0-9])([A-Za-z])", r"\1 \2", out)
    out = re.sub(r"([A-Za-z])([០-៩0-9])", r"\1 \2", out)

    # ៧. ចំនួនទសភាគ (ឧ. 3.14 ឬ ៣,១៤)
    out = re.sub(r"([០-៩0-9]+)[.,]([០-៩0-9]+)", _decimal_to_khmer, out)

    # ៨. ប្រភាគ (ឧ. 1/2, ៣/៤)
    out = re.sub(
        r"([០-៩0-9]+)\s*/\s*([០-៩0-9]+)",
        lambda m: f" {number_to_khmer_words(m.group(1))} ភាគ {number_to_khmer_words(m.group(2))} ",
        out,
    )
    out = out.replace("/", " លើ ")

    # ៩. ស្វ័យគុណ (^2, ^3, ^n, ^4...)
    out = re.sub(r"\^2(?![0-9០-៩])", " ការ៉េ ", out)
    out = re.sub(r"\^3(?![0-9០-៩])", " គូប ", out)
    out = re.sub(
        r"\^([០-៩0-9]+)",
        lambda m: f" ស្វ័យគុណ {number_to_khmer_words(m.group(1))} ",
        out,
    )
    out = re.sub(r"\^([A-Za-z])", r" ស្វ័យគុណ \1 ", out)

    # ១០. មុខងារគណិតវិទ្យា (lim, sin, cos, tan, log, ln)
    for token, word in MATH_FUNCTIONS:
        out = re.sub(rf"\b{re.escape(token)}\b", word, out, flags=re.IGNORECASE)

    # ១១. និមិត្តសញ្ញាគណិតវិទ្យា និងសញ្ញាដក
    for sym, word in EXTRA_MATH_SYMBOLS:
        out = out.replace(sym, word)
    out = re.sub(r"\s*[-–−]\s*", " ដក ", out)

    # ១២. បំប្លែងលេខគត់ទៅជាពាក្យខ្មែរ
    out = re.sub(
        r"[០-៩0-9]+(?:,[០-៩0-9]{3})*",
        lambda m: f" {number_to_khmer_words(m.group(0))} ",
        out,
    )

    # ១៣. អក្សរឡាតាំងទាំងអស់ A-Z (ទោល ឬជាប់គ្នាដូចជា ABC, MN, x, y, z)
    out = re.sub(r"\b[A-Za-z]+\b", _spell_letters, out)

    # ១៤. បន្ថែមចង្វាក់ដកដង្ហើមធម្មជាតិសម្រាប់ភាសាខ្មែរ
    for connector in ["ដូច្នេះ", "ដូចនេះ", "នាំឱ្យ", "គេបាន", "សមមូលនឹង", "ព្រោះថា", "ប៉ុន្តែ"]:
        out = out.replace(connector, f", {connector}")
    out = out.replace("៖", "៖ ")
    out = out.replace("។", "។ ")

    return re.sub(r"\s+", " ", out).strip()
