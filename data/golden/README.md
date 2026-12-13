# Golden labels

These YAML files are the answer key for Probe evals.

- `dev.yaml` — used while building and tuning.
- `holdout.yaml` — opened only for the final report. Never used to tune prompts.

Do **not** edit labels to raise a score. A rise that comes from deleting or softening a hard case is a failure.

Each answer has:

- `answer_id`
- `question_id` (matches `data/rubric.yaml`)
- `text`
- `label`: `follow_up` or `next`
- `missing_fact_id`: fact id when label is `follow_up`, else null
- `relevant_fact_ids`: rubric facts that should rank for retrieval metrics
