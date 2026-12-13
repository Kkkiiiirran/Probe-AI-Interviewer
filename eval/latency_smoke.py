#!/usr/bin/env python3
"""Smoke one wav through VAD + Whisper + decision + TTS and print latency lines.

Usage (from repo root):
  python eval/latency_smoke.py
  python eval/latency_smoke.py --wav data/audio/trap_yes_actually_no.wav
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.turn import create_session, process_audio_turn  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--wav",
        type=Path,
        default=ROOT / "data" / "audio" / "trap_yes_actually_no.wav",
    )
    args = parser.parse_args()
    wav = args.wav
    if not wav.exists():
        print(f"missing wav: {wav}")
        return 1

    sidecar = wav.with_suffix(".json")
    labeled_end = None
    if sidecar.exists():
        labeled_end = json.loads(sidecar.read_text(encoding="utf-8")).get("speech_end_ms")

    session = create_session()
    # Jump to latency question (index 0)
    result = process_audio_turn(session["session_id"], wav, labeled_speech_end_ms=labeled_end)
    lat = result["latency"]
    print(f"wav={wav}")
    print(f"transcript={result.get('transcript')}")
    print(f"decision={result.get('decision')}")
    print(f"missing_fact_id={result.get('missing_fact_id')}")
    print(f"speech_end_ms={lat['speech_end_ms']}")
    print(f"reply_start_ms={lat['reply_start_ms']}")
    print(f"whisper_ms={lat['whisper_ms']}")
    print(f"groq_ms={lat['groq_ms']}")
    print(f"barge_in={result.get('barge_in')}")
    print(f"agent_text={result.get('agent_text')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
