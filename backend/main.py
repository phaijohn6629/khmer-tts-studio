from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field
from tts_engine import DEFAULT_PITCH, DEFAULT_RATE, synthesize_khmer_speech

app = FastAPI(title="Khmer TTS Studio API")

# អនុញ្ញាតឱ្យ Frontend ភ្ជាប់មក Backend បាន (CORS)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=5000)
    voice: str = Field(default="female", pattern="^(male|female)$")
    rate: str = Field(default=DEFAULT_RATE)
    pitch: str = Field(default=DEFAULT_PITCH)
    engine: str = Field(default="standard", pattern="^(standard|google|gemini)$")
    studio: bool = Field(default=True)  # Studio Warmth (ប្រើតែពេលមាន FFmpeg)


@app.get("/")
def health_check():
    return {"status": "ok", "service": "Khmer TTS Studio"}


@app.post("/api/tts")
async def generate_tts(req: TTSRequest):
    try:
        audio_bytes = await synthesize_khmer_speech(
            text=req.text,
            voice_key=req.voice,
            rate=req.rate,
            pitch=req.pitch,
            studio=req.studio,
            engine=req.engine,
        )
        return Response(
            content=audio_bytes,
            media_type="audio/mpeg",
            headers={"Content-Disposition": 'inline; filename="khmer_tts.mp3"'},
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"បំប្លែងសំឡេងបរាជ័យ៖ {str(e)}")