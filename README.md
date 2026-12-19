# Solstice Docs Q&A Assistant (Case Study 5)

New admins type a question and get the exact passage from the docs that answers it, with its source page. If the docs don't cover it, the app says "I don't have an answer for that" instead of guessing. The design document is `SOLUTION_DESIGN.docx`.

## What I built

- Chunking that loses no text (the starter chunker dropped the end of every doc)
- BM25 word search plus a local embedding model (no external API at question time)
- A decision gate that answers or refuses, and shows answers as quotes from the named help page
- A search page with LLM-generated, search-verified suggested questions and a contact-support link on refusals
- An **unanswered-question report** (`GET /unanswered`): refused questions grouped by shared words and sorted by how often they're asked, so the docs team knows which page to write next
- Rate limit, input limits, PII masking in logs, and a keyword-only fallback if the model can't load
- An evaluation script (local or against the live URL) and 47 tests

## Requirement → file

| Requirement | File |
|---|---|
| Search across docs for the right passage | `app/chunker.py`, `app/bm25.py`, `app/embedder.py`, `app/retriever.py` |
| Say "I don't know" instead of making things up | `app/retriever.py` (`_gate`) |
| Report unanswered questions to the docs team | `app/reports.py`, `app/main.py` (`GET /unanswered`) |
| Plain-English question box | `app/static/index.html`, `app/main.py` (`POST /ask`) |
| Run end-to-end on the 5 questions | `scripts/evaluate.py`, `data/example_questions.json` |
| Optional LLM use | `scripts/generate_suggestions.py` (offline suggested questions) |
| Security: rate limit, input limits, PII masking | `app/guard.py`, `app/main.py` |
| Tests | `tests/test_retriever.py`, `tests/test_chunker.py`, `tests/test_bm25.py`, `tests/test_guard.py`, `tests/test_reports.py`, `tests/test_api.py` |
| Hosting | `Dockerfile`, `render.yaml` |

## Key files

`app/retriever.py` · `app/chunker.py` · `app/bm25.py` · `app/text.py` · `app/embedder.py` · `app/guard.py` · `app/reports.py` · `app/main.py` · `app/config.py` · `app/static/index.html` · `scripts/evaluate.py` · `scripts/generate_suggestions.py` · `tests/test_retriever.py` · `tests/test_chunker.py` · `Dockerfile`

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python -m uvicorn app.main:app --port 8000
```

Open http://localhost:8000. The first start downloads the embedding model (about 90 MB) into `.models/`.

## Test and evaluate

```bash
pytest -q                                            # 47 tests
python scripts/evaluate.py                           # 19 questions, writes eval_results.md
python scripts/evaluate.py --keyword-only            # BM25 only
python scripts/evaluate.py --sweep                   # compare embedding weights 0.3-0.7
python scripts/evaluate.py --url <deployed-url>      # same test against the live app
```

Outcomes: **correct**, **safe miss** (refused, though the docs cover it), **WRONG** (wrong doc, or answered something not covered).

## Unanswered-question report

```bash
curl -H "X-Report-Token: $REPORT_TOKEN" http://localhost:8000/unanswered
```

## Deploy

Render: create a Blueprint from the repo (it reads `render.yaml`, Docker runtime). The model is baked into the image at build time. Then check `/health` shows `"mode": "hybrid"`.

## Settings (environment variables)

`MIN_COVERAGE` 0.6 · `MIN_COSINE` 0.35 · `STRONG_COSINE` 0.5 · `WEIGHT_BM25` / `WEIGHT_EMBEDDING` 0.6 / 0.4 · `BM25_B` 0.75 · `WHOLE_DOC_MAX_WORDS` 80 · `RATE_LIMIT_PER_MINUTE` 30 · `EMBEDDINGS_ENABLED` true · `ALLOWED_ORIGINS` empty · `REPORT_TOKEN` (enables the report; Render generates one)

## Trade-offs

- Quoted passages instead of LLM answers: can't invent facts, but less fluent.
- Local embedding model: no data leaves the app, but uses more memory.
- In-memory index: simple and fast for hundreds of docs, but one server only.
- Thresholds were set from 19 test questions, which is a small set.

## Gaps and limitations

- **Known wrong answer:** "Refund policy for monthly plans?" shows the *annual*-plan refund passage. No threshold fixes it; an LLM answer check is the next step.
- Not built: doc upload with roles, audit log, thumbs-up/down feedback, persistent logs, LLM answer check.
- Unanswered questions go to `data/unanswered.jsonl` and the app log. Render wipes the file on restart, so production needs a database.
- Render free plan: sleeps when idle, 512 MB RAM.
- Simple stemmer and English stop words; no typo handling or other languages.
- Rate limit is in memory and per server; the client IP comes from `X-Forwarded-For`, which can be faked.
