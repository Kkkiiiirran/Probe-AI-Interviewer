from __future__ import annotations

import re
from typing import Any

from app.services.rubric import facts_for

_TOKEN = re.compile(r"[a-z0-9]+", re.I)


def _tokens(text: str) -> set[str]:
    return {t.lower() for t in _TOKEN.findall(text)}


def retrieve_facts(question_id: str, answer_text: str, top_k: int | None = None) -> list[dict[str, Any]]:
    """Rank rubric facts for a question by keyword overlap with the answer."""
    facts = facts_for(question_id)
    answer_toks = _tokens(answer_text)
    scored: list[tuple[float, dict[str, Any]]] = []
    for fact in facts:
        fact_toks = _tokens(fact["id"].replace(".", " ") + " " + fact["text"])
        if not fact_toks:
            score = 0.0
        else:
            overlap = len(answer_toks & fact_toks)
            score = overlap / len(fact_toks)
            # Prefer facts whose id stem appears in the answer (system, metric, number...)
            stem = fact["id"].split(".", 1)[-1]
            if stem in answer_toks or any(stem in t for t in answer_toks):
                score += 0.5
            # Heuristic boosts for common answer cues
            if stem == "numbers" and re.search(r"\d", answer_text):
                score += 0.4
            if stem in {"system", "tool", "topic", "symptom"} and len(answer_toks) >= 3:
                score += 0.1
        scored.append((score, {**fact, "score": score}))
    scored.sort(key=lambda x: (-x[0], x[1]["id"]))
    ranked = [item for _, item in scored]
    if top_k is not None:
        return ranked[:top_k]
    return ranked


def retrieved_ids(question_id: str, answer_text: str) -> list[str]:
    return [f["id"] for f in retrieve_facts(question_id, answer_text)]
