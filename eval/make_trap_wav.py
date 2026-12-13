#!/usr/bin/env python3
"""Synthesize the trap wav + sidecar speech_end_ms for latency smoke."""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

OUT_WAV = ROOT / "data" / "audio" / "trap_yes_actually_no.wav"
OUT_JSON = ROOT / "data" / "audio" / "trap_yes_actually_no.json"
TEXT = "Yes, the checkout API... actually I don't remember the number."


async def main() -> int:
    import edge_tts
    import imageio_ffmpeg

    OUT_WAV.parent.mkdir(parents=True, exist_ok=True)
    mp3 = OUT_WAV.with_suffix(".mp3")
    communicate = edge_tts.Communicate(TEXT, "en-US-JennyNeural")
    await communicate.save(str(mp3))

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    proc = subprocess.run(
        [ffmpeg, "-y", "-i", str(mp3), "-ac", "1", "-ar", "16000", str(OUT_WAV)],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        print(proc.stderr[-500:])
        return 1

    with wave.open(str(OUT_WAV), "rb") as wf:
        duration_ms = int(wf.getnframes() / float(wf.getframerate()) * 1000)

    from app.services.vad import speech_end_ms_from_wav

    speech_end_ms = speech_end_ms_from_wav(OUT_WAV)
    OUT_JSON.write_text(json.dumps({"speech_end_ms": speech_end_ms, "text": TEXT}, indent=2), encoding="utf-8")
    mp3.unlink(missing_ok=True)
    print(f"wrote {OUT_WAV}")
    print(f"wrote {OUT_JSON}")
    print(f"duration_ms={duration_ms}")
    print(f"speech_end_ms={speech_end_ms}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
