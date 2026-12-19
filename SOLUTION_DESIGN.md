# Solution Design: Docs Q&A Assistant

## 1. Problem

New admins keep asking support questions that the docs already answer. They should be able to type a question and get the answer straight from the docs. If the docs don't cover it, the tool must say **"I don't have an answer for that"**. It must never make something up.

## 2. Assumptions

- **Users are newly joined admins.** They know technical terms (CSV, SSO, API) but not where things are in the docs, so many questions are short keyword searches.
- Docs are English and the same for every customer.
- Hundreds of docs, light traffic.
- An answer is the **exact passage plus its source page**, not generated text.

## 3. Issues found in the starter code

- The chunker **drops the end of every doc**. The answers to Q-2, Q-3 and Q-4 are in the dropped part, and D-02 and D-05 are lost completely.
- Word-overlap scoring **can't refuse**: the Salesforce question (Q-5) scores the same as a real match.

## 4. Architecture

(See the diagram in SOLUTION_DESIGN.docx.)

1. **Chunking** (`chunker.py`): docs of 80 words or fewer stay whole; longer docs are split into 3-sentence pieces that overlap by one sentence. Nothing is lost.
2. **Search:** **BM25** (`bm25.py`) matches words and is the main signal, since users know the terms. **Embeddings** (`embedder.py`, local model, no external API) match questions worded differently from the docs.
3. **Decision gate** (`retriever.py`): answer if at least 60% of the question's words appear in the passage and the meaning score is ≥ 0.35, or if the meaning score alone is ≥ 0.5. Otherwise refuse.
4. **Answer** shown as a quote from the named help page (best 1–2 sentences), so conditions like "annual plans only" stay visible.
5. **Unanswered questions** are stored and reported to the docs team (see section 5).
6. **Suggested first questions (GenAI)** (`generate_suggestions.py`): an LLM writes likely questions for each doc **offline**, and each is kept only if our own search answers it from that doc.
7. **Guard** (`guard.py`, `main.py`): question length 3–500 characters, 30 questions per minute per IP, CORS off.
8. **Fallback:** if the model can't load, the app runs keyword-only. `/health` shows the mode.

## 5. Unanswered-question report

Every question the tool refuses is a gap in the docs, so refusals are treated as a product signal, not just an error.

- **Stored:** each refusal is appended to `data/unanswered.jsonl` and written to the app log (`main.py`), with emails and phone numbers masked first (`guard.py`).
- **Grouped:** `GET /unanswered` (`reports.py`) groups questions that share at least half their meaningful words ("Do you support Zoom integration?" and "zoom integration" count as one topic) and sorts topics by how often they were asked, with up to 3 example wordings and the last time asked.
- **Protected:** the report needs the `X-Report-Token` header. The token comes from an environment variable; if it isn't set, the endpoint is switched off.
- **Used by:** the docs team, to decide which help page to write next. After a page is added, the same questions start being answered.

**Limit:** on Render the file is wiped on restart, so production needs a database.

## 6. Tech stack

Python 3.12 · FastAPI · Uvicorn · NumPy · fastembed (`all-MiniLM-L6-v2`, ONNX) · BM25 written by hand · pytest · Docker · Render · Gemini (offline, for suggestions only)

## 7. Results

Test set: 5 given questions + 14 of mine (paraphrases, short keyword queries, out-of-scope). Script: `scripts/evaluate.py`.

| Mode | Correct | Refused but covered | Wrong |
|---|---|---|---|
| Keyword only | 11 | 4 | 1 |
| Keyword + embeddings | 13 | 2 | 1 |

*Measured on the first 16 questions.*

- All 5 given questions pass and show the exact answer ("15 minutes", "10,000 rows", "60 requests per minute").
- About 5 ms per question.
- Embedding weights from 0.3 to 0.7 gave identical results: **the gate thresholds decide, not the weights**.
- The meaning-alone bar of 0.5 sits between the highest out-of-scope score (0.43) and the lowest in-scope one (0.50).
- **Known wrong answer:** "Refund policy for monthly plans?" shows the *annual*-plan refund passage. Its meaning score (0.427) is almost the same as Q-2 (0.443), which must be answered, so no threshold can fix it.

## 8. Trade-offs

| Choice | Why | Cost |
|---|---|---|
| Quote the passage, no LLM answer | Can't invent facts | Less fluent |
| Local embedding model | No data leaves the app; works if external APIs are banned | More memory |
| In-memory index | Fast and simple for hundreds of docs | Single server only |
| Thresholds as settings | Tuned without code changes | Set from only 19 test questions |
| Render free plan | Quick to deploy | Sleeps when idle; 512 MB RAM |

## 9. If a requirement changes

| New requirement | How the design copes |
|---|---|
| **10× docs or traffic** | Fine up to thousands of docs. Beyond that, move the index to a search service (e.g. Elasticsearch) so several servers can share it |
| **External APIs banned** | Already met: the model runs inside the app. The LLM is only used offline for suggestions; otherwise suggestions are hand-written |
| **Answers must be written by an LLM** | Generate from the retrieved passage only, with the source cited, and only after the gate passes. The gate still decides whether to answer |
| **Docs change daily** | Rebuild the index on upload (seconds for hundreds of docs), then swap it in one step |
| **Different docs per customer** | Tag each chunk with a customer ID and filter every search by it |
| **Other languages** | Switch to a multilingual embedding model; BM25 needs per-language stop words |
| **Zero wrong answers** | Raise the thresholds (more refusals) and add the LLM answer check |

## 10. Built vs not built

**Built:** chunking, BM25, embeddings, decision gate, search page with suggestion chips and contact-support link, rate limit, input limits, PII masking, unanswered-question report, keyword-only fallback, evaluation script, 47 tests, Dockerfile, Render config.

**Not built:** doc upload with roles, audit log, thumbs-up/down feedback, a database for unanswered questions (the file is wiped on restart), LLM answer check.

## 11. With more time

1. **LLM check** that the passage really answers the question, to fix the monthly-refund case.
2. **Real admin questions** from logs to re-tune the thresholds.
3. **Feedback and persistent logs** to measure wrong answers in production.
4. **Doc upload** for the support team, with roles and an audit log.
