from .base import TTSProvider
from .google import GoogleProvider
from .standard import StandardProvider

# បន្ថែម provider ថ្មី (ឧ. Gemini Audio) នៅទីនេះ — "standard" ជាលំនាំដើម
PROVIDERS = {
    "standard": StandardProvider(),
    "google": GoogleProvider(),
}
DEFAULT_ENGINE = "standard"


def get_provider(name: str) -> TTSProvider:
    provider = PROVIDERS.get(name)
    if provider is None:
        raise ValueError(f"មិនស្គាល់ម៉ាស៊ីនសំឡេង៖ {name}")
    if not provider.is_configured():
        raise ValueError(f"ម៉ាស៊ីន «{name}» មិនទាន់បានកំណត់ API key ក្នុង backend/.env ទេ។")
    return provider
