from __future__ import annotations

import audioop
import wave
from pathlib import Path

from app.config import settings


def speech_end_ms_from_wav(path: Path, frame_ms: int = 30) -> int:
    """Return ms when speech ends after settings.silence_ms of trailing silence.

    Uses RMS energy (no native webrtcvad dependency) so Windows installs stay simple.
    """
    with wave.open(str(path), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        rate = wf.getframerate()
        raw = wf.readframes(wf.getnframes())

    if channels != 1:
        raw = audioop.tomono(raw, sampwidth, 0.5, 0.5)
    if sampwidth != 2:
        raw = audioop.lin2lin(raw, sampwidth, 2)
        sampwidth = 2
    if rate != 16000:
        raw, _ = audioop.ratecv(raw, 2, 1, rate, 16000, None)
        rate = 16000

    bytes_per_frame = int(rate * (frame_ms / 1000.0) * 2)
    silence_needed = max(1, settings.silence_ms // frame_ms)
    # Threshold relative to peak RMS in the file
    peak = 1
    frames_rms: list[int] = []
    for i in range(0, len(raw) - bytes_per_frame + 1, bytes_per_frame):
        frame = raw[i : i + bytes_per_frame]
        rms = audioop.rms(frame, 2)
        frames_rms.append(rms)
        if rms > peak:
            peak = rms

    threshold = max(200, int(peak * 0.12))
    last_speech_frame = -1
    silent_run = 0
    speech_end_frame = None

    for frame_idx, rms in enumerate(frames_rms):
        is_speech = rms >= threshold
        if is_speech:
            last_speech_frame = frame_idx
            silent_run = 0
        elif last_speech_frame >= 0:
            silent_run += 1
            if silent_run >= silence_needed and speech_end_frame is None:
                speech_end_frame = last_speech_frame + 1

    duration_ms = int((len(raw) / 2) / rate * 1000)
    if speech_end_frame is None:
        return duration_ms
    return min(duration_ms, speech_end_frame * frame_ms)


def duration_ms(path: Path) -> int:
    with wave.open(str(path), "rb") as wf:
        return int(wf.getnframes() / float(wf.getframerate()) * 1000)
