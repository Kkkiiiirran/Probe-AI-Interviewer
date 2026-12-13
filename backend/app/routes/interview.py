from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.config import settings
from app.services.turn import create_session, get_session, process_audio_turn, process_text_turn, speak_current_question

router = APIRouter(prefix="/api", tags=["interview"])


class TextTurnRequest(BaseModel):
    session_id: str
    text: str


@router.get("/health")
def health() -> dict:
    return {"ok": True, "service": "probe"}


@router.post("/session")
def start_session() -> dict:
    session = create_session()
    spoken = speak_current_question(session)
    return {
        "session_id": session["session_id"],
        "questions": session["questions"],
        "question_index": 0,
        "agent_text": spoken["text"],
        "agent_audio_path": spoken["audio_path"],
        "agent_audio_url": f"/api/audio/{Path(spoken['audio_path']).name}" if spoken["audio_path"] else None,
    }


@router.get("/session/{session_id}")
def session_status(session_id: str) -> dict:
    try:
        session = get_session(session_id)
    except KeyError as e:
        raise HTTPException(404, "session not found") from e
    return {
        "session_id": session_id,
        "question_index": session["question_index"],
        "done": session["done"],
        "scorecard": session["scorecard"],
        "turns": session["turns"],
    }


@router.post("/turn/text")
def turn_text(body: TextTurnRequest) -> dict:
    try:
        result = process_text_turn(body.session_id, body.text)
    except KeyError as e:
        raise HTTPException(404, "session not found") from e
    audio = result.get("agent_audio_path")
    result["agent_audio_url"] = f"/api/audio/{Path(audio).name}" if audio else None
    return result


@router.post("/turn/audio")
async def turn_audio(
    session_id: str = Form(...),
    audio: UploadFile = File(...),
    labeled_speech_end_ms: int | None = Form(None),
) -> dict:
    try:
        get_session(session_id)
    except KeyError as e:
        raise HTTPException(404, "session not found") from e

    suffix = Path(audio.filename or "turn.wav").suffix or ".wav"
    dest = settings.storage_dir / f"upload_{session_id}_{uuid.uuid4().hex}{suffix}"
    with dest.open("wb") as f:
        shutil.copyfileobj(audio.file, f)

    result = process_audio_turn(session_id, dest, labeled_speech_end_ms=labeled_speech_end_ms)
    audio_path = result.get("agent_audio_path")
    result["agent_audio_url"] = f"/api/audio/{Path(audio_path).name}" if audio_path else None
    return result


@router.get("/audio/{name}")
def get_audio(name: str):
    path = settings.storage_dir / name
    if not path.exists() or not path.is_file():
        raise HTTPException(404, "audio not found")
    media = "audio/mpeg" if path.suffix == ".mp3" else "audio/wav"
    return FileResponse(path, media_type=media)
