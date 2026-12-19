import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import Settings  # noqa: E402
from app.embedder import load_embedder  # noqa: E402
from app.retriever import Retriever, load_docs  # noqa: E402

PROMPT = """You help new admins of an online-course platform.
Read the help article below and write {n} short, plain-language questions that a new admin
would ask and that this article fully answers. Do not ask anything the article does not answer.
Return only a JSON array of strings.

Title: {title}
Article: {content}"""


def candidates_from_gemini(docs: list[dict], per_doc: int, model: str) -> list[dict]:
    from google import genai

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    out = []
    for doc in docs:
        resp = client.models.generate_content(
            model=model, contents=PROMPT.format(n=per_doc, title=doc["title"], content=doc["content"])
        )
        match = re.search(r"\[.*\]", resp.text, re.S)
        for q in json.loads(match.group(0)) if match else []:
            out.append({"question": q.strip(), "doc_id": doc["doc_id"], "source": f"gemini:{model}"})
    return out


def candidates_from_file(path: str) -> list[dict]:
    return json.loads(Path(path).read_text())["candidates"]


def verify(candidates: list[dict], retriever: Retriever) -> tuple[list[dict], list[dict]]:
    kept, dropped = [], []
    for c in candidates:
        result = retriever.ask(c["question"])
        ok = result.answered and result.doc_id == c["doc_id"]
        (kept if ok else dropped).append({**c, "verified_mode": retriever.mode, "reason": result.reason})
    return kept, dropped


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate and verify suggested questions")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--gemini", action="store_true", help="Generate candidates with Gemini (needs GEMINI_API_KEY)")
    source.add_argument("--candidates", help="JSON file of hand-written candidates")
    parser.add_argument("--per-doc", type=int, default=3)
    parser.add_argument("--model", default=os.environ.get("GEMINI_MODEL", "gemini-2.5-flash"))
    parser.add_argument("--max", type=int, default=4, help="How many suggestions to show")
    parser.add_argument("--out", default=str(ROOT / "data/suggested_questions.json"))
    args = parser.parse_args()

    settings = Settings.from_env()
    docs = load_docs(str(ROOT / settings.docs_path))
    retriever = Retriever(docs, settings, load_embedder(settings))

    candidates = candidates_from_gemini(docs, args.per_doc, args.model) if args.gemini else candidates_from_file(args.candidates)
    kept, dropped = verify(candidates, retriever)

    picked, seen_docs = [], set()
    for c in kept:
        if c["doc_id"] not in seen_docs:
            picked.append(c)
            seen_docs.add(c["doc_id"])
    picked = picked[: args.max]

    Path(args.out).write_text(json.dumps({"suggestions": picked, "rejected": dropped}, indent=2) + "\n")
    print(f"candidates: {len(candidates)} · verified: {len(kept)} · rejected: {len(dropped)} · shown: {len(picked)}")
    for d in dropped:
        print(f"  rejected ({d['reason']}): {d['question']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
