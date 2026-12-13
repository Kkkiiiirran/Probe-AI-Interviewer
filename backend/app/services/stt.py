from __future__ import annotations

import time
from functools import lru_cache
from pathlib import Path

import numpy as np
import soundfile as sf
from faster_whisper import WhisperModel

from app.config import settings


@lru_cache(maxsize=1)
def _model() -> WhisperModel:
    return WhisperModel(settings.whisper_model, device="cpu", compute_type="int8")


def _load_audio(path: Path, target_sr: int = 16000) -> np.ndarray:
    audio, sr = sf.read(str(path), always_2d=False)
    if getattr(audio, "ndim", 1) > 1:
        audio = audio.mean(axis=1)
    audio = np.asarray(audio, dtype=np.float32)
    if sr != target_sr and len(audio) > 0:
        # Linear resample without scipy dependency
        duration = len(audio) / float(sr)
        new_len = max(1, int(duration * target_sr))
        x_old = np.linspace(0.0, 1.0, num=len(audio), endpoint=False)
        x_new = np.linspace(0.0, 1.0, num=new_len, endpoint=False)
        audio = np.interp(x_new, x_old, audio).astype(np.float32)
    return audio


def transcribe(path: Path) -> dict:
    t0 = time.perf_counter()
    audio = _load_audio(path)
    segments, info = _model().transcribe(audio, beam_size=1, language="en")
    text = " ".join(s.text.strip() for s in segments).strip()
    whisper_ms = int((time.perf_counter() - t0) * 1000)
    return {
        "text": text,
        "whisper_ms": whisper_ms,
        "language": getattr(info, "language", "en"),
    }
