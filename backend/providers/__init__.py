from .base import TTSProvider
from .gemini import GeminiProvider
from .google import GoogleProvider
from .standard import StandardProvider
from .voxcpm import VoxCPMProvider

# បន្ថែម provider ថ្មី នៅទីនេះ — "standard" ជាលំនាំដើម
PROVIDERS = {
    "standard": StandardProvider(),
    "google": GoogleProvider(),
    "gemini": GeminiProvider(),
    "voxcpm": VoxCPMProvider(),
}
DEFAULT_ENGINE = "standard"


def get_provider(name: str) -> TTSProvider:
    provider = PROVIDERS.get(name)
    if provider is None:
        raise ValueError(f"មិនស្គាល់ម៉ាស៊ីនសំឡេង៖ {name}")
    if not provider.is_configured():
        key_name = {
            "gemini": "GEMINI_API_KEY",
            "google": "GOOGLE_TTS_API_KEY",
            "voxcpm": "VOXCPM_API_URL (ឬដំឡើងកញ្ចប់ voxcpm លើម៉ាស៊ីនផ្ទាល់)",
        }.get(name, "API key")
        raise ValueError(f"ម៉ាស៊ីន «{name}» មិនទាន់បានកំណត់ {key_name} ក្នុង backend/.env ឬតម្លៃនោះទទេ។")
    return provider
