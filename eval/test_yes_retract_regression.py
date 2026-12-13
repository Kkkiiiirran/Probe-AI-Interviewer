#!/usr/bin/env python3
"""Regression: yes-then-retract answers must stay follow_up; complete answers stay next.

Usage (from repo root):
  python eval/test_yes_retract_regression.py

Reads data/golden/dev.yaml; does not modify it.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.decision import decide  # noqa: E402
from app.services.rubric import load_golden  # noqa: E402

RETRACT_IDS = ("d03", "d09", "d14", "d19", "d22")
COMPLETE_ID = "d01"


def main() -> int:
    by_id = {a["answer_id"]: a for a in load_golden("dev")}
    failures: list[str] = []

    for aid in RETRACT_IDS:
        row = by_id[aid]
        result = decide(row["question_id"], row["text"], prompt_mode="checklist")
        if result["decision"] != "follow_up":
            failures.append(
                f"{aid}: expected follow_up, got {result['decision']!r} "
                f"(source={result.get('source')})"
            )
        elif result["missing_fact_id"] != row.get("missing_fact_id"):
            failures.append(
                f"{aid}: expected missing_fact_id={row.get('missing_fact_id')!r}, "
                f"got {result['missing_fact_id']!r}"
            )
        else:
            print(
                f"ok {aid}: follow_up / {result['missing_fact_id']} "
                f"(source={result.get('source')})"
            )

    complete = by_id[COMPLETE_ID]
    result = decide(complete["question_id"], complete["text"], prompt_mode="checklist")
    if result["decision"] != "next":
        failures.append(
            f"{COMPLETE_ID}: expected next, got {result['decision']!r} "
            f"(source={result.get('source')})"
        )
    else:
        print(f"ok {COMPLETE_ID}: next (source={result.get('source')})")

    if failures:
        print("FAILED:")
        for line in failures:
            print(f"  {line}")
        return 1

    print("yes-retract regression: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
