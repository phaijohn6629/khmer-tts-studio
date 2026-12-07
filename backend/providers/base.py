from typing import List, Tuple


class TTSProvider:
    """ចំណុចប្រទាក់រួមសម្រាប់ម៉ាស៊ីន TTS ទាំងអស់។

    - `segments`: [(អត្ថបទដែល normalize រួច, រយៈពេលផ្អាកក្រោយកំណាត់ជា ms), ...]
    - ត្រឡប់ MP3 ជា bytes (នៅក្នុង RAM)។ Provider ទទួលខុសត្រូវលើការដាក់ការផ្អាកដោយខ្លួនឯង។
    - `rate` ជា '-5%' និង `pitch` ជា '-2Hz' (ទម្រង់ edge-tts) — Provider ត្រូវបម្លែងតាមត្រូវការ។
    """

    name = "base"

    def is_configured(self) -> bool:
        """មាន API key / ការកំណត់ចាំបាច់គ្រប់គ្រាន់ឬនៅ។"""
        return True

    async def synthesize(
        self,
        segments: List[Tuple[str, int]],
        voice_key: str,
        rate: str,
        pitch: str,
        volume: str = "+0%",
    ) -> bytes:
        raise NotImplementedError
