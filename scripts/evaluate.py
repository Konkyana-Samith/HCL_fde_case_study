import argparse
import json
import os
import sys
import urllib.request
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import Settings  # noqa: E402
from app.embedder import load_embedder  # noqa: E402
from app.retriever import Retriever, load_docs  # noqa: E402


def load_questions() -> list[dict]:
    core = json.loads((ROOT / "data/example_questions.json").read_text())["example_questions"]
    for q in core:
        q["kind"] = "core"
    extra = json.loads((ROOT / "data/extra_questions.json").read_text())["questions"]
    return core + extra


def classify(expected: str | None, answered: bool, doc_id: str | None) -> str:
    if expected is None:
        return "correct" if not answered else "WRONG"
    if not answered:
        return "safe_miss"
    return "correct" if doc_id == expected else "WRONG"


def ask_url(url: str, question: str, access_key: str) -> dict:
    req = urllib.request.Request(
        url.rstrip("/") + "/ask",
        data=json.dumps({"question": question}).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {access_key}"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())


def run(ask, questions):
    rows = []
    for q in questions:
        r = ask(q["question"])
        outcome = classify(q["expected_doc_id"], r["answered"], r["doc_id"])
        rows.append({**q, **r, "outcome": outcome})
    return rows


def summarize(rows) -> dict:
    return {k: sum(r["outcome"] == k for r in rows) for k in ("correct", "safe_miss", "WRONG")}


def to_markdown(rows, mode: str) -> str:
    counts = summarize(rows)
    lines = [
        f"# Evaluation results ({mode})",
        "",
        f"correct: {counts['correct']} · safe miss (refused, but docs cover it): {counts['safe_miss']} · "
        f"WRONG (answered wrongly or answered out-of-scope): {counts['WRONG']}",
        "",
        "| ID | Kind | Question | Expected | Got | Reason | Coverage | Cosine | Outcome |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['question_id']} | {r['kind']} | {r['question']} | {r['expected_doc_id'] or 'refuse'} | "
            f"{r['doc_id'] or 'refused'} | {r['reason']} | {r['coverage']} | {r['cosine']} | {r['outcome']} |"
        )
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate the docs Q&A assistant")
    parser.add_argument("--url", help="Evaluate a running deployment instead of the local code")
    parser.add_argument("--key", default=os.environ.get("ACCESS_KEY", ""), help="Access key for --url (or set ACCESS_KEY)")
    parser.add_argument("--keyword-only", action="store_true", help="Disable embeddings")
    parser.add_argument("--sweep", action="store_true", help="Compare embedding weights 0.3-0.7")
    parser.add_argument("--out", default=str(ROOT / "eval_results.md"))
    args = parser.parse_args()
    questions = load_questions()

    if args.url:
        if not args.key:
            parser.error("--url needs an access key: pass --key or set ACCESS_KEY")
        rows, mode = run(lambda q: ask_url(args.url, q, args.key), questions), f"live: {args.url}"
    else:
        settings = Settings.from_env()
        if args.keyword_only:
            settings = replace(settings, embeddings_enabled=False)
        docs = load_docs(str(ROOT / settings.docs_path))
        embedder = load_embedder(settings)

        if args.sweep and embedder:
            print("weight_embedding | correct | safe_miss | WRONG")
            for w in (0.3, 0.4, 0.5, 0.6, 0.7):
                s = replace(settings, weight_embedding=w, weight_bm25=1 - w)
                retriever = Retriever(docs, s, embedder)
                c = summarize(run(lambda q: retriever.ask(q).to_dict(), questions))
                print(f"{w:16} | {c['correct']:7} | {c['safe_miss']:9} | {c['WRONG']:5}")
            return 0

        retriever = Retriever(docs, settings, embedder)
        rows, mode = run(lambda q: retriever.ask(q).to_dict(), questions), retriever.mode

    report = to_markdown(rows, mode)
    Path(args.out).write_text(report)
    print(report)
    core_failed = any(r["kind"] == "core" and r["outcome"] != "correct" for r in rows)
    wrong = summarize(rows)["WRONG"]
    return 1 if core_failed or wrong else 0


if __name__ == "__main__":
    sys.exit(main())
