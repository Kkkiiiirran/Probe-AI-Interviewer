# Probe NOTES

## Standing decisions

- Per question: if incomplete, ask 2–5 follow-ups (LLM-phrased from the answer; rephrase on retries). Complete answers still advance immediately.
- Precision over recall.
- Labels under `data/golden/` are frozen.
- Keyword retrieval is enough for four questions (no embeddings).
- Whisper default stays `base` (tiny passed decision checks on the trap wav but was slower).

## Phase A before-number (for the submitted chat)

Command: `python eval/run_eval.py --split dev`

Recorded:

- precision=1.0000
- recall=0.5833
- task_completion=0.7727
- MRR=1.0000
- nDCG=1.0000
- wrong_ids: d03, d09, d14, d19, d22

All five wrongs were the same mode: answers that start with “Yes” and name a system/tool, then retract. Checklist hit `rule_yes_lead` and returned `next` too early.

## After this session

- Removed `rule_yes_lead`; `_RETRACT` handles those rows.
- Dev checklist: precision=1.0000, recall=1.0000, task_completion=**1.0000** (was 0.7727), wrong_ids: none.
- Holdout checklist: precision=1.0000, recall=1.0000, task_completion=**1.0000**, wrong_ids: none.
- Vague / dev (cost check): precision=0.5455, recall=1.0000, task_completion=0.2273, avg_tokens=272.2, avg_groq_ms=476.2; wrong_ids d01, d02, d03, d04, d06, d07, d08, d10, d11, d12, d13, d14, d16, d17, d18, d21, d22.
- Regression: `python eval/test_yes_retract_regression.py` (d03/d09/d14/d19/d22 → follow_up + gold missing; d01 stays next).
- Trap wav: decision=follow_up / latency.numbers, barge_in=false, reply_start > speech_end; kept Whisper `base` over `tiny`.
- Gold under `data/golden/` was not edited. Details in `reports/holdout.md`.

## Skills

- `/eval-failures` → `.cursor/skills/eval-failures/SKILL.md`
- `/eval-report` → `.cursor/skills/eval-report/SKILL.md`
