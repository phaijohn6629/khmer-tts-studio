# VoxCPM2 Server សម្រាប់ Google Colab (Tesla T4) — បង្កើនល្បឿន Inference
# Contract: GET /health, POST /synthesize → audio/wav (ដូច modal_voxcpm_server.py)
import base64, inspect, io, os, tempfile, threading
from contextlib import asynccontextmanager
from typing import Optional

import numpy as np
import soundfile as sf
import torch
from scipy.signal import resample_poly
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from voxcpm import VoxCPM

MODEL_ID = os.getenv("VOXCPM_MODEL_ID", "openbmb/VoxCPM2")
TIMESTEPS = int(os.getenv("VOXCPM_TIMESTEPS", "5"))   # លំនាំដើម 5 (លឿនបំផុត; អតិបរមា 10)
OUT_SR = int(os.getenv("VOXCPM_OUT_SR", "24000"))      # 24000 = WAV តូចជាង 2 ដង; 0 = រក្សា 48kHz
API_KEY = os.getenv("VOXCPM_API_KEY", "").strip()      # ទទេ = មិនត្រួតពិនិត្យ

model = None
gpu_lock = threading.Lock()  # T4 មួយ៖ បម្រើម្តងមួយសំណើ


class SynthesizeReq(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    voice: str = "female"
    style_prompt: str = ""
    prompt_wav_b64: Optional[str] = None
    prompt_text: Optional[str] = None
    cfg_value: float = Field(default=2.0, ge=1.0, le=3.0)  # Stability ពី UI


def _max_len(text: str) -> int:
    """កំណត់ប្រវែងអតិបរមាតាមអត្ថបទ ដើម្បីកុំខ្ជះខ្ជាយ GPU លើប្រយោគខ្លី។"""
    return min(2048, max(256, len(text) * 12))


def _generate(text: str, **kw):
    """ហៅ model.generate ដោយបិទ denoiser និងកំណត់ timesteps/max_len។
    ឈ្មោះ parameter ខុសគ្នាតាមកំណែ voxcpm (max_length / max_len) ដូច្នេះពិនិត្យ signature។"""
    params = inspect.signature(model.generate).parameters
    kw["inference_timesteps"] = TIMESTEPS
    cap = _max_len(text)
    for name in ("max_length", "max_len"):
        if name in params:
            kw[name] = cap
            break
    if "denoise" in params:
        kw["denoise"] = False
    with gpu_lock:
        return model.generate(text=text, **kw)


def _force_fp16():
    """T4 មិនគាំទ្រ bfloat16 ដោយផ្ទាល់ (ធ្លាក់ទៅ emulation យឺត) → បម្លែងទៅ float16។"""
    if not torch.cuda.is_available() or torch.cuda.is_bf16_supported():
        return False
    try:
        model.tts_model.half()
        print("បម្លែង model ទៅ float16 (T4)")
        return True
    except Exception as err:
        print(f"float16 មិនបាន៖ {err}")
        return False


def _to_wav_bytes(wav) -> bytes:
    wav = np.asarray(wav, dtype=np.float32)
    sr = getattr(getattr(model, "tts_model", None), "sample_rate", 48000)
    if OUT_SR and sr != OUT_SR:
        g = np.gcd(sr, OUT_SR)
        wav = resample_poly(wav, OUT_SR // g, sr // g).astype(np.float32)
        sr = OUT_SR
    buf = io.BytesIO()
    sf.write(buf, wav, sr, format="WAV", subtype="PCM_16")
    return buf.getvalue()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global model
    # ១) បិទ ZipEnhancer denoiser ពេលផ្ទុក model
    sig = inspect.signature(VoxCPM.from_pretrained).parameters
    kw = {"load_denoiser": False} if "load_denoiser" in sig else {}
    if "zipenhancer_model_id" in sig and not kw:
        kw["zipenhancer_model_id"] = None
    model = VoxCPM.from_pretrained(MODEL_ID, **kw)
    # ២) Warmup ស្រាល ដើម្បីឱ្យការចុចដំបូងរបស់អ្នកប្រើលឿនដែរ
    fp16 = _force_fp16()
    try:
        out = _generate("(A calm, clear voice.)សួស្តី", cfg_value=2.0)
        if fp16 and not np.isfinite(np.asarray(out, dtype=np.float32)).all():
            print("float16 ផ្តល់ NaN → ត្រឡប់ទៅ float32")
            model.tts_model.float()
        print("Warmup រួចរាល់")
    except Exception as err:
        print(f"Warmup បរាជ័យ (មិនប៉ះពាល់ server)៖ {err}")
        if fp16:
            model.tts_model.float()
    yield


app = FastAPI(lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok", "model": MODEL_ID, "timesteps": TIMESTEPS, "out_sr": OUT_SR, "ready": model is not None}


@app.post("/synthesize")
def synthesize(req: SynthesizeReq, authorization: Optional[str] = Header(default=None)):
    if API_KEY and authorization != f"Bearer {API_KEY}":
        raise HTTPException(status_code=401, detail="Unauthorized")
    if model is None:
        raise HTTPException(status_code=503, detail="Model កំពុងផ្ទុក")
    if req.prompt_wav_b64:
        with tempfile.NamedTemporaryFile(suffix=".wav") as tmp:
            tmp.write(base64.b64decode(req.prompt_wav_b64))
            tmp.flush()
            prompt = (req.prompt_text or "").strip() or "សួស្តីប្អូនៗ"
            wav = _generate(req.text, prompt_wav_path=tmp.name, prompt_text=prompt,
                            cfg_value=req.cfg_value)
    else:
        style = req.style_prompt or "A calm, clear, natural adult voice."
        wav = _generate(f"({style}){req.text}", cfg_value=req.cfg_value)
    return Response(content=_to_wav_bytes(wav), media_type="audio/wav")
