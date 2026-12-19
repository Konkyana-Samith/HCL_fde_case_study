import json
import logging
from dataclasses import asdict, dataclass

import numpy as np

from .bm25 import BM25
from .chunker import Chunk, chunk_doc
from .config import Settings
from .text import tokenize

REFUSAL_TEXT = "I don't have an answer for that in our documentation."
log = logging.getLogger("docs_qa")


@dataclass
class Answer:
    question: str
    answered: bool
    answer: str
    doc_id: str | None
    title: str | None
    reason: str
    coverage: float
    cosine: float | None
    bm25: float

    def to_dict(self) -> dict:
        return asdict(self)


def is_valid_doc(doc) -> bool:
    return isinstance(doc, dict) and all(
        isinstance(doc.get(k), str) and doc[k].strip() for k in ("doc_id", "title", "content")
    )


def load_docs(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        raw = json.load(f).get("docs", [])
    docs = [d for d in raw if is_valid_doc(d)]
    if len(docs) != len(raw):
        log.warning("skipped %d invalid doc(s) in %s", len(raw) - len(docs), path)
    return docs


class Retriever:
    def __init__(self, docs: list[dict], settings: Settings, embedder=None):
        self.settings = settings
        self.embedder = embedder
        self.chunks: list[Chunk] = [
            c
            for d in docs
            for c in chunk_doc(d, settings.whole_doc_max_words, settings.chunk_window, settings.chunk_overlap)
        ]
        indexed_texts = [f"{c.title}. {c.text}" for c in self.chunks]
        token_lists = [tokenize(t) for t in indexed_texts]
        self.chunk_terms = [set(t) for t in token_lists]
        self.bm25 = BM25(token_lists, settings.bm25_k1, settings.bm25_b)
        self.vectors = embedder.embed(indexed_texts) if embedder and indexed_texts else None

    @property
    def mode(self) -> str:
        if self.embedder is None:
            return "keyword_only"
        return "hybrid"

    def ask(self, question: str) -> Answer:
        if not self.chunks:
            return self._refuse(question, "no_documents", 0.0, None, 0.0)
        query_terms = tokenize(question)
        if not query_terms:
            return self._refuse(question, "no_meaningful_terms", 0.0, None, 0.0)

        bm25 = np.array(self.bm25.scores(query_terms))
        bm25_norm = bm25 / bm25.max() if bm25.max() > 0 else bm25

        cosines = None
        combined = bm25_norm
        if self.vectors is not None:
            query_vec = self.embedder.embed([question])[0]
            cosines = np.clip(self.vectors @ query_vec, 0.0, 1.0)
            combined = self.settings.weight_bm25 * bm25_norm + self.settings.weight_embedding * cosines

        best = int(np.argmax(combined))
        unique_terms = set(query_terms)
        coverage = len(unique_terms & self.chunk_terms[best]) / len(unique_terms)
        cosine = float(cosines[best]) if cosines is not None else None
        answered, reason = self._gate(coverage, cosine)

        if not answered:
            return self._refuse(question, reason, coverage, cosine, float(bm25[best]))

        chunk = self.chunks[best]
        return Answer(
            question=question,
            answered=True,
            answer=self._highlight(chunk, question, unique_terms),
            doc_id=chunk.doc_id,
            title=chunk.title,
            reason=reason,
            coverage=round(coverage, 3),
            cosine=None if cosine is None else round(cosine, 3),
            bm25=round(float(bm25[best]), 3),
        )

    def _gate(self, coverage: float, cosine: float | None) -> tuple[bool, str]:
        s = self.settings
        if cosine is None:
            return (True, "keyword_match") if coverage >= s.min_coverage else (False, "low_keyword_coverage")
        if coverage >= s.min_coverage and cosine >= s.min_cosine:
            return True, "words_and_meaning"
        if cosine >= s.strong_cosine:
            return True, "meaning_only"
        return False, "low_confidence"

    def _highlight(self, chunk: Chunk, question: str, query_terms: set[str], max_sentences: int = 2) -> str:
        overlaps = [len(query_terms & set(tokenize(s))) for s in chunk.sentences]
        if max(overlaps) == 0 and self.embedder is not None:
            sims = self.embedder.embed(list(chunk.sentences)) @ self.embedder.embed([question])[0]
            ranked = sorted(range(len(chunk.sentences)), key=lambda i: -sims[i])
        else:
            ranked = sorted(range(len(chunk.sentences)), key=lambda i: (-overlaps[i], i))
            ranked = [i for i in ranked if overlaps[i] > 0] or [0]
        keep = sorted(ranked[:max_sentences])
        return " ".join(chunk.sentences[i] for i in keep)

    def _refuse(self, question, reason, coverage, cosine, bm25) -> Answer:
        return Answer(
            question=question,
            answered=False,
            answer=REFUSAL_TEXT,
            doc_id=None,
            title=None,
            reason=reason,
            coverage=round(coverage, 3),
            cosine=None if cosine is None else round(cosine, 3),
            bm25=round(bm25, 3),
        )
