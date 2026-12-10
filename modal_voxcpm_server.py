from typing import Optional
import base64, io, os, tempfile, modal
from fastapi import Header, HTTPException
from pydantic import BaseModel, Field

app = modal.App("khmer-tts-voxcpm2")
image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("ffmpeg", "libsndfile1")
    .pip_install("voxcpm", "soundfile", "fastapi[standard]", "huggingface_hub")
    .run_commands("python3 -c \"from voxcpm import VoxCPM; VoxCPM.from_pretrained('openbmb/VoxCPM2')\"")
)

class SynthesizeReq(BaseModel):
    text: str
    voice: str = "female"
    style_prompt: str = ""
    prompt_wav_b64: Optional[str] = None
    prompt_text: Optional[str] = None
    cfg_value: float = Field(default=2.0, ge=1.0, le=3.0)  # Stability ពី UI

@app.cls(image=image, gpu="L4", scaledown_window=120)
class VoxCPMService:
    @modal.enter()
    def load_model(self):
        from voxcpm import VoxCPM
        self.model = VoxCPM.from_pretrained("openbmb/VoxCPM2")

    # modal.fastapi_endpoint(method="POST")
    @modal.fastapi_endpoint(method="POST")
    def synthesize(self, req: SynthesizeReq):
        import soundfile as sf
        from fastapi.responses import Response
        if req.prompt_wav_b64:
            with tempfile.NamedTemporaryFile(suffix=".wav") as tmp:
                tmp.write(base64.b64decode(req.prompt_wav_b64))
                tmp.flush()
                prompt = (req.prompt_text or "").strip() or "សួស្តីប្អូន់ៈ"
                wav = self.model.generate(text=req.text, prompt_wav_path=tmp.name, prompt_text=prompt, cfg_value=req.cfg_value, inference_timesteps=8)
        else:
            style = req.style_prompt or "A calm, clear, natural adult voice."
            wav = self.model.generate(text=f"({style}){req.text}", cfg_value=req.cfg_value, inference_timesteps=8)
        buf = io.BytesIO()
        sf.write(buf, wav, 48000, format="WAV", subtype="PCM_16")
        return Response(content=buf.getvalue(), media_type="audio/wav")
