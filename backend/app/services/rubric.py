from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from app.config import settings


@lru_cache(maxsize=1)
def load_rubric() -> dict[str, Any]:
    path = settings.data_dir / "rubric.yaml"
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def get_question(question_id: str) -> dict[str, Any]:
    for q in load_rubric()["questions"]:
        if q["id"] == question_id:
            return q
    raise KeyError(f"unknown question_id: {question_id}")


def all_questions() -> list[dict[str, Any]]:
    return list(load_rubric()["questions"])


def facts_for(question_id: str) -> list[dict[str, str]]:
    return list(get_question(question_id)["facts"])


def load_golden(split: str) -> list[dict[str, Any]]:
    path = settings.data_dir / "golden" / f"{split}.yaml"
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return list(data["answers"])
