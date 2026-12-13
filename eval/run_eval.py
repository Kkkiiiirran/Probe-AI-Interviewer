#!/usr/bin/env python3
"""Run Probe decision eval on a golden split.

Usage (from repo root):
  python eval/run_eval.py --split dev
  python eval/run_eval.py --split holdout --prompt-mode vague
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import settings  # noqa: E402
from app.services.decision import decide  # noqa: E402
from app.services.metrics import mean, mrr, ndcg, precision_recall, task_completion  # noqa: E402
from app.services.rubric import load_golden  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Probe decision eval")
    parser.add_argument("--split", choices=["dev", "holdout"], default="dev")
    parser.add_argument(
        "--prompt-mode",
        choices=["checklist", "vague"],
        default=None,
        help="Override decision prompt mode (default: settings.decision_prompt_mode)",
    )
    parser.add_argument("--json", action="store_true", help="Also print per-row JSON")
    args = parser.parse_args()

    answers = load_golden(args.split)
    rows = []
    wrong = []

    for ans in answers:
        result = decide(ans["question_id"], ans["text"], prompt_mode=args.prompt_mode)
        row = {
            "answer_id": ans["answer_id"],
            "question_id": ans["question_id"],
            "text": ans["text"],
            "label": ans["label"],
            "missing_fact_id": ans.get("missing_fact_id"),
            "relevant_fact_ids": ans.get("relevant_fact_ids") or [],
            "pred_decision": result["decision"],
            "pred_missing_fact_id": result["missing_fact_id"],
            "retrieved_fact_ids": result["retrieved_fact_ids"],
            "groq_ms": result["groq_ms"],
            "total_tokens": result["total_tokens"],
            "prompt_tokens": result["prompt_tokens"],
            "completion_tokens": result["completion_tokens"],
            "prompt_mode": result["prompt_mode"],
        }
        decision_ok = row["pred_decision"] == row["label"]
        fact_ok = True
        if row["label"] == "follow_up":
            fact_ok = row["pred_missing_fact_id"] == row["missing_fact_id"]
        row["correct"] = decision_ok and fact_ok
        rows.append(row)
        if not row["correct"]:
            wrong.append(row)

    y_true = [r["label"] for r in rows]
    y_pred = [r["pred_decision"] for r in rows]
    precision, recall = precision_recall(y_true, y_pred)
    tc = task_completion(rows)
    mrr_scores = [mrr(r["retrieved_fact_ids"], r["relevant_fact_ids"]) for r in rows]
    ndcg_scores = [ndcg(r["retrieved_fact_ids"], r["relevant_fact_ids"]) for r in rows]
    tokens = [r["total_tokens"] for r in rows]
    groq_times = [r["groq_ms"] for r in rows]

    print(f"split={args.split}")
    print(f"prompt_mode={args.prompt_mode or settings.decision_prompt_mode}")
    print(f"n={len(rows)}")
    print(f"precision={precision:.4f}")
    print(f"recall={recall:.4f}")
    print(f"task_completion={tc:.4f}")
    print(f"MRR={mean(mrr_scores):.4f}")
    print(f"nDCG={mean(ndcg_scores):.4f}")
    print(f"avg_tokens_per_turn={mean([float(t) for t in tokens]):.1f}")
    print(f"avg_groq_ms={mean([float(t) for t in groq_times]):.1f}")
    print(f"wrong_count={len(wrong)}")
    print("wrong_ids:")
    for r in wrong:
        print(
            f"  {r['answer_id']}: label={r['label']} pred={r['pred_decision']} "
            f"missing={r['missing_fact_id']} pred_missing={r['pred_missing_fact_id']} "
            f"| {r['text'][:80]}"
        )

    if args.json:
        print("---json---")
        print(json.dumps({"rows": rows, "wrong": wrong}, indent=2))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
