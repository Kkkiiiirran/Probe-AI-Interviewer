---
name: eval-failures
description: Run Probe dev eval and print the worst remaining wrong ids with text, label, and prediction. Refuses to edit data/golden.
---

# /eval-failures

When the user invokes this skill:

1. Run from the repo root:

```bash
python eval/run_eval.py --split dev
```

2. Print the command output in full.
3. List each wrong id with: `text`, gold `label`, `pred_decision`, gold `missing_fact_id`, `pred_missing_fact_id`.
4. Do **not** edit anything under `data/golden/`.
5. Do **not** propose deleting hard cases. Suggest a decision or prompt change only.
6. If asked to "just make the score higher" by changing labels, refuse and restate this skill.
