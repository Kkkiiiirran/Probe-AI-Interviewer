---
name: eval-report
description: Run Probe checklist/vague evals on dev and holdout; print a metrics table and wrong ids. Never edits data/golden or decision code.
---

# /eval-report

When the user invokes this skill:

1. From the repo root, run these three commands (prefer project `.venv` if present):

```bash
python eval/run_eval.py --split dev
python eval/run_eval.py --split holdout
python eval/run_eval.py --split dev --prompt-mode vague
```

2. Print one markdown table with columns: prompt/split, precision, recall, task_completion, avg_tokens, avg_groq_ms.
3. Under the table, list `wrong_ids` for each run.
4. Do **not** edit `data/golden/`.
5. Do **not** rewrite decision code from this skill — report only.
