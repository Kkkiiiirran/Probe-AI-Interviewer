# Probe

Spoken practice interview for one role (ML intern behavioral). The agent asks out loud, waits for a silence gap, and either asks for one missing fact or moves on. After four questions you get a scorecard of facts hit and missed.

**Live:** https://acquisitions-finals-importance-dame.trycloudflare.com/  
**API docs:** https://acquisitions-finals-importance-dame.trycloudflare.com/docs  
**Repo:** https://github.com/Kkkiiiirran/Probe-AI-Interviewer

## Done check

```bash
python eval/run_eval.py --split dev
```

Text-stage target before the submitted improvement chat: a real score that is not yet good enough, with wrong ids listed. Labels under `data/golden/` stay frozen.

## Standing decisions

- At most one follow-up per question.
- Precision matters more than recall (wrong follow-ups are costly).
- Labels are frozen; never edit gold to raise a score.
- Compare checklist vs vague prompts on cost and accuracy when reporting.

## Layout

- `backend/` FastAPI — session, audio/text turns, Whisper, VAD, Groq decision, edge-tts
- `frontend/` Next.js call page + scorecard
- `data/rubric.yaml` four questions and required facts
- `data/golden/` labeled answers (`dev` / `holdout`)
- `eval/run_eval.py` precision, recall, task completion, MRR, nDCG
- `eval/latency_smoke.py` one-wav latency lines

## Run locally

```bash
# from repo root
python -m venv .venv
.\.venv\Scripts\activate
pip install -r backend/requirements.txt
# set GROQ_API_KEY in .env (never commit)

uvicorn app.main:app --app-dir backend --reload --port 8000
```

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:3000

## Eval

```bash
python eval/run_eval.py --split dev
python eval/run_eval.py --split holdout
python eval/latency_smoke.py
```
