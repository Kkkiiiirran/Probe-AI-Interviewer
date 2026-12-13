from __future__ import annotations

import math
from typing import Any


def precision_recall(y_true: list[str], y_pred: list[str], positive: str = "follow_up") -> tuple[float, float]:
    tp = fp = fn = 0
    for t, p in zip(y_true, y_pred, strict=True):
        if p == positive and t == positive:
            tp += 1
        elif p == positive and t != positive:
            fp += 1
        elif p != positive and t == positive:
            fn += 1
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    return precision, recall


def task_completion(rows: list[dict[str, Any]]) -> float:
    if not rows:
        return 0.0
    ok = 0
    for r in rows:
        if r["pred_decision"] != r["label"]:
            continue
        if r["label"] == "next":
            ok += 1
        elif r["pred_missing_fact_id"] == r["missing_fact_id"]:
            ok += 1
    return ok / len(rows)


def mrr(ranked_ids: list[str], relevant_ids: list[str]) -> float:
    relevant = set(relevant_ids)
    for i, rid in enumerate(ranked_ids, start=1):
        if rid in relevant:
            return 1.0 / i
    return 0.0


def ndcg(ranked_ids: list[str], relevant_ids: list[str], k: int | None = None) -> float:
    relevant = set(relevant_ids)
    if k is None:
        k = len(ranked_ids)
    gains = [1.0 if rid in relevant else 0.0 for rid in ranked_ids[:k]]
    dcg = sum(g / math.log2(i + 1) for i, g in enumerate(gains, start=1))
    ideal = sorted(gains, reverse=True)
    idcg = sum(g / math.log2(i + 1) for i, g in enumerate(ideal, start=1))
    return (dcg / idcg) if idcg else 0.0


def mean(xs: list[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0
