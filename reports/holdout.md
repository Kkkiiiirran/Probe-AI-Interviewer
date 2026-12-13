# Holdout report

Generated from frozen labels in `data/golden/holdout.yaml`. Labels were not edited.

## Checklist prompt (default)

Command: `python eval/run_eval.py --split holdout`

| metric | value |
| --- | --- |
| n | 8 |
| precision | 1.0000 |
| recall | 1.0000 |
| task_completion | 1.0000 |
| MRR | 1.0000 |
| nDCG | 1.0000 |
| avg_tokens_per_turn | 0.0 |
| avg_groq_ms | 0.0 |

### Worst ids

None (`wrong_count=0`). Phase A `h02` yes-then-retract miss cleared after removing `rule_yes_lead`.

## Dev: checklist vs vague (cost / accuracy)

Same 22 dev clips. From `/eval-report`:

| prompt/split | precision | recall | task_completion | avg_tokens | avg_groq_ms |
| --- | --- | --- | --- | --- | --- |
| checklist / dev | 1.0000 | 1.0000 | 1.0000 | 0.0 | 0.0 |
| checklist / holdout | 1.0000 | 1.0000 | 1.0000 | 0.0 | 0.0 |
| vague / dev | 0.5455 | 1.0000 | 0.2273 | 272.2 | 476.2 |

Checklist is cheaper and more precise. Vague over-asks follow-ups and burns tokens.

**wrong_ids**

- checklist / dev: (none)
- checklist / holdout: (none)
- vague / dev: d01, d02, d03, d04, d06, d07, d08, d10, d11, d12, d13, d14, d16, d17, d18, d21, d22

## Latency smoke (one wav)

Command: `python eval/latency_smoke.py`  
File: `data/audio/trap_yes_actually_no.wav`  
Compare: separate processes with `WHISPER_MODEL=base` vs `WHISPER_MODEL=tiny` (no `silence_ms` / VAD change).

Done checks on both runs: `decision=follow_up`, `missing_fact_id=latency.numbers`, `barge_in=false`, `reply_start_ms > speech_end_ms`.

| field | base | tiny |
| --- | --- | --- |
| transcript | Yes, the check out API. Actually, I don't remember the number. | Yes, the checkout API. Actually, I don't remember the number. |
| decision | follow_up | follow_up |
| missing_fact_id | latency.numbers | latency.numbers |
| speech_end_ms | 3870 | 3870 |
| reply_start_ms | 4843 | 4870 |
| whisper_ms | 1734 | 6736 |
| groq_ms | 0 | 0 |
| barge_in | false | false |

**Selected model: `base` (default unchanged).** Tiny still hits the same follow-up decision, but `whisper_ms` is higher on this machine/path, so it is not adopted. Latency win must come from a faster STT path that still clears the done checks — not from shortening `silence_ms`.

p50/p95 on a single smoke file are that one observation; expand once more wavs exist. Barge-in rate on the smoke set: **0**.

## Phase A before-number (dev)

- task_completion **0.7727**
- wrong_ids: **d03, d09, d14, d19, d22** (all yes-then-retract)

## After (this session)

- checklist / dev task_completion **1.0000** (precision **1.0000**)
- checklist / holdout task_completion **1.0000**
- regression: `python eval/test_yes_retract_regression.py`
