# Solution Design: Docs Q&A Assistant

Case Study 5 · Solstice Learning

## 1. Problem

New admins keep asking support questions that the docs already answer. They should be able to type a question and get the answer straight from the docs. If the docs don't cover it, the tool must say **"I don't have an answer for that"**. It must never make something up.

## 2. Assumptions

- **Users are newly joined admins.** They know technical terms (CSV, SSO, API) but not where things are in the docs, so many questions are short keyword searches.
- **Three roles:** admins ask questions; editors on the support team maintain the help pages; managers review what's missing and who changed what. Each person has their own access key.
- Docs are English and the same for every customer.
- Hundreds of docs, light traffic.
- An answer is the **exact passage plus its source page**, not generated text.

## 3. Issues found in the starter code

- The chunker **drops the end of every doc**. The answers to Q-2, Q-3 and Q-4 are in the dropped part, and D-02 and D-05 are lost completely.
- Word-overlap scoring **can't refuse**: the Salesforce question (Q-5) scores the same as a real match.

## 4. Architecture

[[DIAGRAM]]

*Figure 1. Every request passes authentication and validation. A question is scored by BM25 and embeddings, and the decision gate either answers with a quoted passage or refuses and stores the question. Editors' doc changes rebuild the index. Suggested questions are generated offline.*

1. **Authentication and validation** (`auth.py`, `main.py`): every request carries a personal access key; the role decides what it may do. Questions must be 3–500 characters; docs are checked on upload and on load; 30 questions per minute per user.
2. **Chunking** (`chunker.py`): docs of 80 words or fewer stay whole; longer docs are split into 3-sentence pieces that overlap by one sentence. Nothing is lost.
3. **Search:** **BM25** (`bm25.py`) matches words and is the main signal, since users know the terms. **Embeddings** (`embedder.py`, local model, no external API) match questions worded differently from the docs.
4. **Decision gate** (`retriever.py`): answer if at least 60% of the question's words appear in the passage and the meaning score is ≥ 0.35, or if the meaning score alone is ≥ 0.5. Otherwise refuse.
5. **Answer** shown as a quote from the named help page (best 1–2 sentences), so conditions like "annual plans only" stay visible.
6. **Doc management** (`main.py`): editors add, update or delete pages. A new index is built and swapped in one step, and each change is written to the **audit log** with the editor's name.
7. **Unanswered questions** are stored and reported to the docs team (section 6).
8. **Suggested first questions (GenAI)** (`generate_suggestions.py`): an LLM writes likely questions for each doc offline; each is kept only if our own search answers it from that doc.
9. **Fallback:** if the model can't load, the app runs keyword-only. `/health` shows the mode.

## 5. Roles and access

| Endpoint | Admin | Editor | Manager |
|---|---|---|---|
| Sign in and ask a question (`GET /me`, `POST /ask`) | Yes | Yes | Yes |
| List, add, update, delete docs (`/docs`) | No | Yes | No |
| Unanswered report (`GET /unanswered`) | No | Yes | Yes |
| Audit log (`GET /audit`) | No | No | Yes |

Missing or wrong key: `401`. Wrong role: `403`. Keys are compared in constant time and loaded from an environment variable, never stored in code.

The page (`index.html`) asks `GET /me` after sign-in and shows only that role's tabs: admins see **Ask**; editors also see **Help pages** (add, edit, delete) and **Unanswered**; managers also see **Unanswered** and **Audit log**. Hiding tabs is only for convenience: the server checks the role on every request.

## 6. Unanswered-question report

Every refused question is a gap in the docs, so refusals are treated as a product signal, not just an error.

- **Stored:** each refusal is appended to `data/unanswered.jsonl` and the app log, with emails and phone numbers masked first (`guard.py`).
- **Grouped:** `GET /unanswered` (`reports.py`) groups questions that share at least half their meaningful words ("Do you support Zoom integration?" and "zoom integration" count as one topic) and sorts topics by how often they're asked.
- **Used by:** editors, to decide which page to write next. Once it's added, the same questions start being answered.

## 7. Tech stack

Python 3.12 · FastAPI · Uvicorn · Pydantic · NumPy · fastembed (`all-MiniLM-L6-v2`, ONNX) · BM25 written by hand · pytest · Docker · Render · Gemini (offline, for suggestions only)

## 8. Results

Test set: 5 given questions + 14 of mine (paraphrases, short keyword queries, out-of-scope). Script: `scripts/evaluate.py`.

| Mode | Correct | Refused but covered | Wrong |
|---|---|---|---|
| Keyword only | 11 | 4 | 1 |
| Keyword + embeddings | 13 | 2 | 1 |

*Measured on the first 16 questions.*

- All 5 given questions pass and show the exact answer ("15 minutes", "10,000 rows", "60 requests per minute").
- About 5 ms per question. 77 automated tests.
- Embedding weights from 0.3 to 0.7 gave identical results: **the gate thresholds decide, not the weights**.
- **Known wrong answer:** "Refund policy for monthly plans?" shows the *annual*-plan refund passage. Its meaning score (0.427) is almost the same as Q-2 (0.443), which must be answered, so no threshold can fix it.

## 9. Trade-offs

| Choice | Why | Cost |
|---|---|---|
| Quote the passage, no LLM answer | Can't invent facts | Less fluent |
| Local embedding model | No data leaves the app; works if external APIs are banned | More memory |
| Personal access keys | Simple, and every action is tied to a person | No expiry, no SSO |
| In-memory index, rebuilt on change | Fast and simple for hundreds of docs | Single server only |
| Files for docs, audit and unanswered | No database to run | Render wipes them on restart |
| Thresholds as settings | Tuned without code changes | Set from only 19 test questions |

## 10. If a requirement changes

| New requirement | How the design copes |
|---|---|
| **10× docs or traffic** | Fine up to thousands of docs. Beyond that, move the index to a search service (e.g. Elasticsearch) and the files to a database, so several servers can share them |
| **External APIs banned** | Already met: the model runs inside the app. The LLM is only used offline for suggestions; otherwise suggestions are hand-written |
| **Answers must be written by an LLM** | Generate from the retrieved passage only, with the source cited, and only after the gate passes. The gate still decides whether to answer |
| **Docs change daily** | Already supported: editors upload, and the index is rebuilt in seconds and swapped in one step. Needs persistent storage in production |
| **Login through company SSO** | Replace access keys with the SSO identity in `auth.py`; roles and endpoint rules stay the same |
| **Different docs per customer** | Tag each chunk with a customer ID and filter every search by the user's customer |
| **Zero wrong answers** | Raise the thresholds (more refusals) and add the LLM answer check |

## 11. Built vs not built

**Built:** sign-in page and access-key authentication with admin, editor and manager roles, each with its own screens; query and doc validation; doc upload, update and delete with audit log; chunking, BM25, embeddings, decision gate; unanswered-question report; search page with suggestion chips; rate limit per user; PII masking; keyword-only fallback; evaluation script; 77 tests; Dockerfile and Render config.

**Not built:** SSO login, a database (files are wiped on Render restart), thumbs-up/down feedback, LLM answer check.

## 12. With more time

1. **LLM check** that the passage really answers the question, to fix the monthly-refund case.
2. **A database** for docs, the audit log and unanswered questions, so nothing is lost on restart.
3. **SSO login** instead of access keys.
4. **Real admin questions** from the unanswered report to re-tune the thresholds.
