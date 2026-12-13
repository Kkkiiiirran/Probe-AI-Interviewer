from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any

from app.config import settings
from app.services.audio_convert import ensure_wav
from app.services.decision import decide, facts_hit_missed, generate_follow_up
from app.services.rubric import all_questions
from app.services.stt import transcribe
from app.services.tts import synthesize_sync
from app.services.vad import duration_ms, speech_end_ms_from_wav

# In-memory sessions for the MVP
_SESSIONS: dict[str, dict[str, Any]] = {}


def create_session() -> dict[str, Any]:
    questions = all_questions()
    sid = uuid.uuid4().hex
    session = {
        "session_id": sid,
        "question_index": 0,
        "follow_up_count": 0,
        "prior_follow_ups": [],
        "turns": [],
        "scorecard": [],
        "done": False,
        "questions": [{"id": q["id"], "prompt": q["prompt"]} for q in questions],
    }
    _SESSIONS[sid] = session
    return session


def get_session(session_id: str) -> dict[str, Any]:
    if session_id not in _SESSIONS:
        raise KeyError(session_id)
    return _SESSIONS[session_id]


def current_question(session: dict[str, Any]) -> dict[str, Any] | None:
    idx = session["question_index"]
    qs = all_questions()
    if idx >= len(qs):
        return None
    return qs[idx]


def speak_current_question(session: dict[str, Any]) -> dict[str, Any]:
    q = current_question(session)
    if q is None:
        return {"done": True, "text": None, "audio_path": None}
    audio = synthesize_sync(q["prompt"], settings.storage_dir / f"q_{session['session_id']}_{q['id']}.mp3")
    return {"done": False, "question_id": q["id"], "text": q["prompt"], "audio_path": str(audio)}


def _reset_follow_ups(session: dict[str, Any]) -> None:
    session["follow_up_count"] = 0
    session["prior_follow_ups"] = []


def _advance_question(session: dict[str, Any]) -> str:
    session["question_index"] += 1
    _reset_follow_ups(session)
    nxt = current_question(session)
    if nxt is None:
        session["done"] = True
        return "That is the end of the practice interview. Here is your scorecard."
    return nxt["prompt"]


def _apply_answer(
    session: dict[str, Any],
    q: dict[str, Any],
    answer_text: str,
    decision: dict[str, Any],
) -> tuple[str, bool]:
    """Return (agent_text, advanced).

    Complete answer → next question.
    Incomplete → follow-up while count < max; must try at least min times before giving up.
    Follow-ups are LLM-phrased from the user's words (rephrased on retries).
    """
    hit_miss = facts_hit_missed(q["id"], answer_text, decision)
    count = int(session.get("follow_up_count") or 0)
    min_n = settings.follow_up_min
    max_n = settings.follow_up_max

    if decision["decision"] == "next":
        session["scorecard"].append(
            {
                "question_id": q["id"],
                "answer_text": answer_text,
                "decision": "next",
                "missing_fact_id": None,
                "follow_up_text": None,
                "follow_up_count": count,
                "facts_hit": hit_miss["facts_hit"],
                "facts_missed": [],
            }
        )
        return _advance_question(session), True

    # Incomplete — keep probing until max, but do not abandon before min attempts
    if count < max_n:
        attempt = count + 1
        agent_text = generate_follow_up(
            q["id"],
            answer_text,
            decision.get("missing_fact_id"),
            prior_follow_ups=list(session.get("prior_follow_ups") or []),
            attempt=attempt,
        )
        session["follow_up_count"] = attempt
        session.setdefault("prior_follow_ups", []).append(agent_text)
        session["scorecard"].append(
            {
                "question_id": q["id"],
                "answer_text": answer_text,
                "decision": "follow_up",
                "missing_fact_id": decision.get("missing_fact_id"),
                "follow_up_text": agent_text,
                "follow_up_count": attempt,
                "facts_hit": hit_miss["facts_hit"],
                "facts_missed": hit_miss["facts_missed"],
            }
        )
        return agent_text, False

    # Exhausted max follow-ups (and min is already satisfied since max >= min)
    session["scorecard"].append(
        {
            "question_id": q["id"],
            "answer_text": answer_text,
            "decision": "next_after_follow_ups",
            "missing_fact_id": decision.get("missing_fact_id"),
            "follow_up_text": None,
            "follow_up_count": count,
            "facts_hit": hit_miss["facts_hit"],
            "facts_missed": hit_miss["facts_missed"],
        }
    )
    # If somehow max < min misconfigured, still advance after max
    _ = min_n
    return _advance_question(session), True


def process_audio_turn(
    session_id: str,
    wav_path: Path,
    *,
    labeled_speech_end_ms: int | None = None,
) -> dict[str, Any]:
    """Run one user audio turn: VAD → Whisper → decide → TTS."""
    session = get_session(session_id)
    if session["done"]:
        return {"done": True, "session": session}

    q = current_question(session)
    if q is None:
        session["done"] = True
        return {"done": True, "session": session}

    # Back-compat for sessions created before this change
    session.setdefault("follow_up_count", 0)
    session.setdefault("prior_follow_ups", [])

    wav = ensure_wav(wav_path)
    speech_end = speech_end_ms_from_wav(wav)
    barge_in = (
        speech_end < labeled_speech_end_ms if labeled_speech_end_ms is not None else False
    )

    stt = transcribe(wav)
    reply_pipeline_start = time.perf_counter()
    decision = decide(q["id"], stt["text"])
    agent_text, advance = _apply_answer(session, q, stt["text"], decision)

    tts_path = settings.storage_dir / f"reply_{session_id}_{uuid.uuid4().hex}.mp3"
    synthesize_sync(agent_text, tts_path)
    reply_start_ms = int((time.perf_counter() - reply_pipeline_start) * 1000)
    logged_reply_start = speech_end + reply_start_ms

    turn_log = {
        "question_id": q["id"],
        "transcript": stt["text"],
        "speech_end_ms": speech_end,
        "reply_start_ms": logged_reply_start,
        "pipeline_ms": reply_start_ms,
        "whisper_ms": stt["whisper_ms"],
        "groq_ms": decision["groq_ms"],
        "decision": decision["decision"],
        "missing_fact_id": decision["missing_fact_id"],
        "retrieved_fact_ids": decision["retrieved_fact_ids"],
        "follow_up_count": session.get("follow_up_count"),
        "barge_in": barge_in,
        "audio_duration_ms": duration_ms(wav),
        "labeled_speech_end_ms": labeled_speech_end_ms,
        "agent_text": agent_text,
        "agent_audio_path": str(tts_path),
        "advanced": advance,
        "done": session["done"],
    }
    session["turns"].append(turn_log)

    log_path = settings.storage_dir / f"turns_{session_id}.jsonl"
    with log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(turn_log) + "\n")

    return {
        "done": session["done"],
        "transcript": stt["text"],
        "agent_text": agent_text,
        "agent_audio_path": str(tts_path),
        "decision": decision["decision"],
        "missing_fact_id": decision["missing_fact_id"],
        "follow_up_count": session.get("follow_up_count"),
        "latency": {
            "speech_end_ms": speech_end,
            "reply_start_ms": logged_reply_start,
            "whisper_ms": stt["whisper_ms"],
            "groq_ms": decision["groq_ms"],
            "pipeline_ms": reply_start_ms,
        },
        "barge_in": barge_in,
        "scorecard": session["scorecard"] if session["done"] else None,
        "question_index": session["question_index"],
        "session_id": session_id,
    }


def process_text_turn(session_id: str, text: str) -> dict[str, Any]:
    """Text-only turn for demos without mic."""
    session = get_session(session_id)
    if session["done"]:
        return {"done": True, "session": session}
    q = current_question(session)
    if q is None:
        session["done"] = True
        return {"done": True, "scorecard": session["scorecard"]}

    session.setdefault("follow_up_count", 0)
    session.setdefault("prior_follow_ups", [])

    decision = decide(q["id"], text)
    agent_text, _advance = _apply_answer(session, q, text, decision)

    audio = synthesize_sync(agent_text, settings.storage_dir / f"reply_{session_id}_{uuid.uuid4().hex}.mp3")
    return {
        "done": session["done"],
        "transcript": text,
        "agent_text": agent_text,
        "agent_audio_path": str(audio),
        "decision": decision["decision"],
        "missing_fact_id": decision["missing_fact_id"],
        "follow_up_count": session.get("follow_up_count"),
        "scorecard": session["scorecard"] if session["done"] else None,
        "question_index": session["question_index"],
        "session_id": session_id,
        "latency": {"groq_ms": decision["groq_ms"]},
    }
