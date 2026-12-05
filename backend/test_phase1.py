import asyncio
from pathlib import Path
from tts_engine import synthesize_khmer_speech

OUTPUT_DIR = Path("test_outputs")
OUTPUT_DIR.mkdir(exist_ok=True)


async def run_tests():
    sample_short = "សួស្តី! នេះជាការសាកល្បងប្រព័ន្ធបំប្លែងអត្ថបទខ្មែរទៅជាសំឡេង។"
    sample_long = (
        "ការសិក្សាគណិតវិទ្យាជួយអភិវឌ្ឍការគិតបែបឡូជីខល និងការដោះស្រាយបញ្ហា។ " * 25
    )

    tests = [
        ("1_female_normal.mp3", sample_short, "female", "+0%", "+0Hz"),
        ("2_male_normal.mp3", sample_short, "male", "+0%", "+0Hz"),
        ("3_female_fast.mp3", sample_short, "female", "+20%", "+0Hz"),
        ("4_male_long_text.mp3", sample_long, "male", "+0%", "+0Hz"),
    ]

    for filename, text, voice, rate, pitch in tests:
        print(f"កំពុងបំប្លែង៖ {filename} ({len(text)} តួអក្សរ)...")
        audio_bytes = await synthesize_khmer_speech(
            text=text, voice_key=voice, rate=rate, pitch=pitch
        )
        out_path = OUTPUT_DIR / filename
        out_path.write_bytes(audio_bytes)
        print(f"ជោគជ័យ -> {out_path} ({len(audio_bytes) / 1024:.1f} KB)")


if __name__ == "__main__":
    asyncio.run(run_tests())