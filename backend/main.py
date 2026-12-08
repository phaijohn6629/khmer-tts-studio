from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field
from quota import check_quota, log_usage
from tts_engine import DEFAULT_PITCH, DEFAULT_RATE, synthesize_khmer_speech

app = FastAPI(title="Khmer TTS Studio API")

# អនុញ្ញាតឱ្យ Frontend ភ្ជាប់មក Backend បាន (CORS)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # រួមទាំង localhost:5501 និង 127.0.0.1:5501
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=5000)
    voice: str = Field(default="female", pattern="^(male|female)$")
    rate: str = Field(default=DEFAULT_RATE)
    pitch: str = Field(default=DEFAULT_PITCH)
    engine: str = Field(default="standard", pattern="^(standard|google|gemini|voxcpm)$")
    studio: bool = Field(default=True)  # Studio Warmth (ប្រើតែពេលមាន FFmpeg)
    uid: str = Field(default="guest")  # សម្គាល់អ្នកប្រើប្រាស់សម្រាប់គិតកូតា


@app.get("/")
def health_check():
    return {"status": "ok", "service": "Khmer TTS Studio"}


@app.get("/api/quota/{uid}")
def get_quota(uid: str):
    """ពិនិត្យកូតាដែលនៅសល់សម្រាប់បង្ហាញលើ Frontend"""
    _, quota_info = check_quota(uid, "gemini", 0)
    return quota_info


@app.post("/api/tts")
async def generate_tts(req: TTSRequest):
    char_count = len(req.text)

    # ១. ពិនិត្យកូតាមុនពេលហៅ Gemini / Google TTS
    allowed, quota_info = check_quota(req.uid, req.engine, char_count)
    if not allowed:
        raise HTTPException(status_code=429, detail=quota_info)

    try:
        # ២. បង្កើតសំឡេង
        audio_bytes = await synthesize_khmer_speech(
            text=req.text,
            voice_key=req.voice,
            rate=req.rate,
            pitch=req.pitch,
            studio=req.studio,
            engine=req.engine,
        )

        # ៣. កត់ត្រាការប្រើប្រាស់បន្ទាប់ពី Generate ជោគជ័យ
        log_usage(req.uid, req.engine, char_count)

        return Response(
            content=audio_bytes,
            media_type="audio/mpeg",
            headers={"Content-Disposition": 'inline; filename="khmer_tts.mp3"'},
        )
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"បំប្លែងសំឡេងបរាជ័យ៖ {str(e)}")