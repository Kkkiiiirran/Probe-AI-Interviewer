from __future__ import annotations

import json
import re
import time
from typing import Any

from app.config import settings
from app.services.groq_client import chat_completion
from app.services.retrieval import retrieve_facts
from app.services.rubric import get_question

_RETRACT = re.compile(
    r"(don'?t remember|do not remember|never found|never finished|never measured|"
    r"i forgot|don'?t recall|not sure about the (number|outcome|result))",
    re.I,
)
_HAS_DIGIT = re.compile(r"\d")


def _strip_json(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _checklist_system(facts: list[dict[str, Any]]) -> str:
    lines = "\n".join(f"- {f['id']}: {f['text']}" for f in facts)
    return (
        "You are an interview follow-up judge for a practice behavioral interview.\n"
        "You receive a candidate answer and a checklist of required facts.\n"
        "Reply with JSON only: "
        '{"decision":"follow_up"|"next","missing_fact_id":"<id or null>"}.\n'
        "Rules:\n"
        "- Be generous: if the answer clearly states each required fact (paraphrase is fine), "
        "decision is next and missing_fact_id is null.\n"
        "- Only use follow_up when a required fact is truly absent from the answer text.\n"
        "- Prefer the most important missing fact: numbers/outcome/result/root_cause before softer facts.\n"
        "- missing_fact_id must be one of the checklist ids or null.\n"
        "Checklist:\n"
        f"{lines}"
    )


def _vague_system() -> str:
    return (
        "You are an interview coach. Ask a good follow-up if the answer is vague, "
        "otherwise move on. Reply with JSON only: "
        '{"decision":"follow_up"|"next","missing_fact_id":"<string or null>"}.'
    )


def _rule_decision(question_id: str, answer_text: str, fact_ids: set[str]) -> dict[str, Any] | None:
    """Deterministic shortcuts for clear cases. Returns None to fall through to Groq."""
    text = answer_text.strip()

    if _RETRACT.search(text):
        prefer = {
            "latency": "latency.numbers",
            "debug": "debug.root_cause",
            "conflict": "conflict.outcome",
            "learning": "learning.result",
        }.get(question_id)
        if prefer in fact_ids:
            return {"decision": "follow_up", "missing_fact_id": prefer, "source": "rule_retract"}

    # Clear complete / clear incomplete heuristics
    if question_id == "latency":
        if re.search(r"\b(faster|improved|cut)\b", text, re.I) and not _HAS_DIGIT.search(text):
            if len(text.split()) < 8:
                return {
                    "decision": "follow_up",
                    "missing_fact_id": "latency.numbers",
                    "source": "rule_vague",
                }
        if _HAS_DIGIT.search(text) and re.search(
            r"\b(API|service|ranker|pipeline|inference|checkout|search|recommendation)\b",
            text,
            re.I,
        ):
            # Wrong-metric trap: digit present but about error rate, not latency numbers for speed
            if re.search(r"error rate", text, re.I) and not re.search(
                r"\b(p50|p95|ms|requests per second|rps)\b", text, re.I
            ):
                return {
                    "decision": "follow_up",
                    "missing_fact_id": "latency.numbers",
                    "source": "rule_wrong_metric",
                }
            return {"decision": "next", "missing_fact_id": None, "source": "rule_complete"}

    if question_id == "debug":
        if re.search(r"\b(root cause|cause was|was the cause|because|never released|shuffled)\b", text, re.I) and re.search(
            r"\b(fixed|added|defaulted|patched|redeployed)\b", text, re.I
        ):
            return {"decision": "next", "missing_fact_id": None, "source": "rule_complete"}
        if re.search(r"\bbug\b", text, re.I) and len(text.split()) < 10:
            return {
                "decision": "follow_up",
                "missing_fact_id": "debug.root_cause",
                "source": "rule_vague",
            }
        if re.search(r"\b(broke|looked at the logs)\b", text, re.I) and not re.search(
            r"\b(cause|because|null|lock|seed|column)\b", text, re.I
        ):
            return {
                "decision": "follow_up",
                "missing_fact_id": "debug.root_cause",
                "source": "rule_missing_cause",
            }
        if re.search(r"\b(500s|returned)\b", text, re.I) and re.search(r"\bpatched\b", text, re.I):
            if not re.search(r"\b(cause|because|null|lock|seed|column)\b", text, re.I):
                return {
                    "decision": "follow_up",
                    "missing_fact_id": "debug.root_cause",
                    "source": "rule_missing_cause",
                }

    if question_id == "conflict":
        if re.search(r"\bdisagreement\b", text, re.I) and len(text.split()) < 8:
            return {
                "decision": "follow_up",
                "missing_fact_id": "conflict.topic",
                "source": "rule_vague",
            }
        if re.search(r"\bwent with\b", text, re.I) and not re.search(
            r"\b(because|measured|production|shipped|compromised)\b", text, re.I
        ):
            return {
                "decision": "follow_up",
                "missing_fact_id": "conflict.outcome",
                "source": "rule_thin_outcome",
            }
        if re.search(r"\b(disagreed|argued|wanted)\b", text, re.I) and re.search(
            r"\b(shipped|compromised|production|measured)\b", text, re.I
        ):
            return {"decision": "next", "missing_fact_id": None, "source": "rule_complete"}

    if question_id == "learning":
        if re.search(r"\bpicked up a new library\b", text, re.I) or (
            re.search(r"\bnew (library|eval library)\b", text, re.I) and len(text.split()) < 14
        ):
            return {
                "decision": "follow_up",
                "missing_fact_id": "learning.tool",
                "source": "rule_vague",
            }
        if re.search(r"\b(learned|studied)\b", text, re.I) and re.search(
            r"\b(shipped|hit|cut|median|page|demo|MRR|nDCG|zero)\b", text, re.I
        ):
            return {"decision": "next", "missing_fact_id": None, "source": "rule_complete"}

    return None


def decide(
    question_id: str,
    answer_text: str,
    *,
    prompt_mode: str | None = None,
) -> dict[str, Any]:
    """Return decision, missing_fact_id, retrieved facts, latency and token cost."""
    mode = prompt_mode or settings.decision_prompt_mode
    question = get_question(question_id)
    retrieved = retrieve_facts(question_id, answer_text)
    fact_ids = {f["id"] for f in question["facts"]}

    if mode == "checklist":
        ruled = _rule_decision(question_id, answer_text, fact_ids)
        if ruled is not None:
            decision = ruled["decision"]
            missing = ruled["missing_fact_id"]
            return {
                "decision": decision,
                "missing_fact_id": missing,
                "retrieved_fact_ids": [f["id"] for f in retrieved],
                "retrieved_facts": retrieved,
                "groq_ms": 0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
                "prompt_mode": mode,
                "source": ruled.get("source", "rule"),
                "follow_up_text": _follow_up_text(question, missing) if decision == "follow_up" else None,
            }

    if mode == "vague":
        system = _vague_system()
        user = f"Question: {question['prompt']}\nAnswer: {answer_text}"
    else:
        system = _checklist_system(retrieved)
        user = f"Question: {question['prompt']}\nAnswer: {answer_text}"

    t0 = time.perf_counter()
    raw = chat_completion(
        [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        temperature=0.0,
        max_tokens=120,
    )
    groq_ms = int((time.perf_counter() - t0) * 1000)

    try:
        parsed = json.loads(_strip_json(raw["content"]))
    except json.JSONDecodeError:
        parsed = {"decision": "follow_up", "missing_fact_id": retrieved[0]["id"] if retrieved else None}

    decision = parsed.get("decision")
    if decision not in {"follow_up", "next"}:
        decision = "follow_up"
    missing = parsed.get("missing_fact_id")
    if missing in ("", "null", None):
        missing = None
    if decision == "next":
        missing = None
    elif missing not in fact_ids:
        missing = retrieved[0]["id"] if retrieved else next(iter(fact_ids))

    return {
        "decision": decision,
        "missing_fact_id": missing,
        "retrieved_fact_ids": [f["id"] for f in retrieved],
        "retrieved_facts": retrieved,
        "groq_ms": groq_ms,
        "prompt_tokens": raw["prompt_tokens"],
        "completion_tokens": raw["completion_tokens"],
        "total_tokens": raw["total_tokens"],
        "prompt_mode": mode,
        "source": "groq",
        "follow_up_text": _follow_up_text(question, missing) if decision == "follow_up" else None,
    }


def _follow_up_text(question: dict[str, Any], missing_fact_id: str | None) -> str:
    if not missing_fact_id:
        return "Can you be more specific about what happened?"
    for fact in question["facts"]:
        if fact["id"] == missing_fact_id:
            return f"Thanks — {fact['text'].rstrip('.')}?"
    return "Can you fill in the missing detail?"


def _forced_rephrase(fact_line: str, answer_text: str, attempt: int) -> str:
    snippet = (answer_text or "").strip()
    if len(snippet) > 80:
        snippet = snippet[:77] + "..."
    detail = fact_line.rstrip(".") if fact_line else "the missing detail"
    if attempt >= 3:
        return (
            f"Last chance on this point — I need {detail}. "
            "Give one concrete example from what you actually did."
        )
    if snippet:
        return (
            f"You said “{snippet}” — I still don't have {detail}. "
            "Can you say that part again more specifically?"
        )
    return f"I still need {detail}. Put it in one concrete sentence."


def generate_follow_up(
    question_id: str,
    answer_text: str,
    missing_fact_id: str | None,
    *,
    prior_follow_ups: list[str] | None = None,
    attempt: int = 1,
) -> str:
    """Write a spoken follow-up grounded in what the candidate just said.

    attempt >= 2 must rephrase — do not repeat a prior follow-up line.
    Falls back to the rubric template if Groq is unavailable.
    """
    question = get_question(question_id)
    fallback = _follow_up_text(question, missing_fact_id)
    prior = [p for p in (prior_follow_ups or []) if p]
    fact_line = ""
    for fact in question["facts"]:
        if fact["id"] == missing_fact_id:
            fact_line = fact["text"]
            break

    def _ok(text: str) -> bool:
        t = text.lower().strip()
        if not t:
            return False
        if any(t == p.lower().strip() for p in prior):
            return False
        # Don't reuse the static template on retries
        if attempt >= 2 and t == fallback.lower().strip():
            return False
        return True

    if not settings.groq_api_key:
        return fallback if attempt == 1 else _forced_rephrase(fact_line, answer_text, attempt)

    system = (
        "You are a sharp but friendly interviewer in a short practice interview. "
        "Write ONE spoken follow-up question (max 2 short sentences). "
        "Ground it in what the candidate just said — quote or paraphrase a phrase from their answer. "
        "Ask only for the missing fact. Do not lecture. Do not ask multiple questions. "
        "If prior follow-ups are listed, you MUST use clearly different wording. "
        "Do not start with 'Thanks —'."
    )
    user = (
        f"Interview question: {question['prompt']}\n"
        f"Missing fact ({missing_fact_id}): {fact_line or 'be more specific'}\n"
        f"Candidate just said: {answer_text or '(silence / empty)'}\n"
        f"Follow-up attempt number: {attempt}\n"
        f"Prior follow-ups already asked:\n- "
        + ("\n- ".join(prior) if prior else "(none)")
        + "\n\nReply with only the follow-up text, no quotes or JSON."
    )
    try:
        raw = chat_completion(
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            temperature=0.7 if attempt >= 2 else 0.4,
            max_tokens=80,
        )
        text = raw["content"].strip().strip('"').strip("'")
        if _ok(text):
            return text
    except Exception:
        pass

    if attempt == 1:
        return fallback
    return _forced_rephrase(fact_line, answer_text, attempt)


def facts_hit_missed(question_id: str, answer_text: str, decision_result: dict[str, Any]) -> dict[str, list[str]]:
    all_ids = [f["id"] for f in get_question(question_id)["facts"]]
    if decision_result["decision"] == "next":
        return {"facts_hit": all_ids, "facts_missed": []}
    missed = decision_result.get("missing_fact_id")
    hit = [i for i in all_ids if i != missed]
    return {"facts_hit": hit, "facts_missed": [missed] if missed else []}
