# Solstice Docs Q&A Assistant (Case Study 5)

New admins type a question and get the exact passage from the docs that answers it, with its source page. If the docs don't cover it, the app says "I don't have an answer for that" instead of guessing. The design document is `SOLUTION_DESIGN.docx`.

## What I built

- **Authentication and roles:** a sign-in page with a personal access key; the page shows each role its own tabs. **Admin** asks questions; **editor** also manages help pages and reads the unanswered report; **manager** also reads the unanswered report and the audit log
- **Validation:** questions 3–500 characters, docs checked on upload and on load, 30 questions per minute per user
- Chunking that loses no text (the starter chunker dropped the end of every doc)
- BM25 word search plus a local embedding model (no external API at question time)
- A decision gate that answers or refuses, and shows answers as quotes from the named help page
- **Doc management:** editors add or delete pages; the index is rebuilt and swapped in one step; every change is in the **audit log** with the editor's name
- **Unanswered-question report:** refused questions grouped by shared words, sorted by how often they're asked
- A search page with search-verified suggested questions and a contact-support link on refusals
- PII masking, keyword-only fallback, an evaluation script and 77 tests

## Requirement → file

| Requirement | File |
|---|---|
| Separate admin, editor and manager authorities | `app/auth.py`, `app/main.py` (`require`) |
| Validate queries and docs | `app/main.py` (`AskRequest`, `DocIn`), `app/retriever.py` (`is_valid_doc`) |
| Search across docs for the right passage | `app/chunker.py`, `app/bm25.py`, `app/embedder.py`, `app/retriever.py` |
| Say "I don't know" instead of making things up | `app/retriever.py` (`_gate`) |
| Editors upload docs; audit of who changed what | `app/main.py` (`POST /docs`, `DELETE /docs`, `GET /audit`) |
| Report unanswered questions | `app/reports.py`, `app/main.py` (`GET /unanswered`) |
| Question box, and role-based pages for editors and managers | `app/static/index.html` |
| Run end-to-end on the 5 questions | `scripts/evaluate.py` |
| Optional LLM use | `scripts/generate_suggestions.py` (offline suggested questions) |
| Rate limit, PII masking | `app/guard.py` |
| Tests | `tests/` (`test_auth.py`, `test_api.py`, `test_retriever.py`, ...) |

## Key files

`app/main.py` · `app/auth.py` · `app/retriever.py` · `app/chunker.py` · `app/bm25.py` · `app/text.py` · `app/embedder.py` · `app/guard.py` · `app/reports.py` · `app/static/index.html` · `scripts/evaluate.py` · `tests/test_api.py` · `tests/test_auth.py` · `Dockerfile`

## Endpoints and roles

| Endpoint | Who |
|---|---|
| `GET /me`, `POST /ask` | admin, editor, manager |
| `GET /docs`, `POST /docs`, `DELETE /docs/{doc_id}` | editor |
| `GET /unanswered` | editor, manager |
| `GET /audit` | manager |
| `GET /health`, `GET /suggestions`, `/`, `/api-docs` (interactive API docs) | public |

Missing or wrong key: `401`. Wrong role: `403`. No users configured: `503`.

## Run locally (Windows PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
$env:AUTH_USERS = Get-Content auth_users.example.json -Raw
python -m uvicorn app.main:app --port 8000
```

Open http://localhost:8000 and enter an access key from `auth_users.example.json` (demo keys only). The first start downloads the model into `.models/`.

## Test and evaluate

```bash
pytest -q                                                 # 77 tests
python scripts/evaluate.py                                # 19 questions, local
python scripts/evaluate.py --sweep                        # compare embedding weights
python scripts/evaluate.py --url <url> --key <access-key> # against a running app
```

## Deploy

Render Blueprint from the repo (`render.yaml`, Docker). Set `AUTH_USERS` in the Render dashboard with real keys (JSON like the example file). Check `/health` shows `"mode": "hybrid"` and `"auth_configured": true`.

## Settings

`AUTH_USERS` · `MIN_COVERAGE` 0.6 · `MIN_COSINE` 0.35 · `STRONG_COSINE` 0.5 · `WEIGHT_BM25` 0.6 · `BM25_B` 0.75 · `RATE_LIMIT_PER_MINUTE` 30 · `EMBEDDINGS_ENABLED` true

## Trade-offs

- Quoted passages, not LLM answers: can't invent facts, but less fluent.
- Access keys in an environment variable: simple and per-person, but no expiry and no SSO.
- In-memory index rebuilt on every doc change: simple for hundreds of docs, one server only.
- Thresholds were set from 19 test questions.

## Gaps and limitations

- **Known wrong answer:** "Refund policy for monthly plans?" shows the *annual*-plan passage. Next step: an LLM answer check.
- On Render the disk is wiped on restart: uploaded docs, the audit log and unanswered questions are lost. Production needs a database.
- No login page or SSO; keys are managed by editing `AUTH_USERS`.
- Not built: thumbs-up/down feedback, LLM answer check, typo tolerance, other languages.
