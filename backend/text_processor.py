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