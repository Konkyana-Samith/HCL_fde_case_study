import json
from dataclasses import replace

import pytest

from app.config import Settings
from app.retriever import Retriever
from conftest import ROOT, FakeEmbedder

CORE = json.loads((ROOT / "data/example_questions.json").read_text())["example_questions"]


@pytest.mark.parametrize("q", CORE, ids=[q["question_id"] for q in CORE])
def test_core_questions_keyword_only(keyword_retriever, q):
    result = keyword_retriever.ask(q["question"])
    if q["expected_doc_id"] is None:
        assert not result.answered
    else:
        assert result.answered and result.doc_id == q["expected_doc_id"]


@pytest.mark.parametrize(
    "question,fact",
    [
        ("How long do I have to use a password reset link before it expires?", "15 minutes"),
        ("What's the maximum number of rows I can export to CSV?", "10,000 rows"),
        ("What are the API rate limits for the Growth plan?", "60 requests per minute"),
    ],
)
def test_highlight_contains_the_actual_answer(keyword_retriever, question, fact):
    assert fact in keyword_retriever.ask(question).answer


@pytest.mark.parametrize("question", ["", "   ", "how do I", "is it the?"])
def test_questions_without_meaningful_words_are_refused(keyword_retriever, question):
    result = keyword_retriever.ask(question)
    assert not result.answered and result.reason == "no_meaningful_terms"


def test_out_of_scope_refused(keyword_retriever):
    for q in ("Do you support Zoom integration?", "Is there a mobile app?"):
        assert not keyword_retriever.ask(q).answered


def test_refusal_never_returns_a_source(keyword_retriever):
    result = keyword_retriever.ask("Can I connect Solstice to Salesforce?")
    assert result.doc_id is None and result.title is None


def test_hybrid_mode_uses_embeddings(docs):
    retriever = Retriever(docs, replace(Settings(), min_cosine=0.0), FakeEmbedder())
    assert retriever.mode == "hybrid"
    result = retriever.ask("What are the API rate limits for the Growth plan?")
    assert result.answered and result.doc_id == "D-06" and result.cosine is not None


def test_meaning_only_path_needs_strong_cosine(docs):
    settings = replace(Settings(), min_coverage=1.1, strong_cosine=0.99)
    retriever = Retriever(docs, settings, FakeEmbedder())
    exact_text = f"{retriever.chunks[3].title}. {retriever.chunks[3].text}"
    result = retriever.ask(exact_text)
    assert result.answered and result.reason == "meaning_only"


def test_invalid_docs_are_skipped_on_load(tmp_path):
    from app.retriever import load_docs

    path = tmp_path / "docs.json"
    path.write_text(json.dumps({"docs": [
        {"doc_id": "D-1", "title": "Good", "content": "Reset your password from the login page."},
        {"doc_id": "D-2", "title": "No content"},
        {"doc_id": "D-3", "title": "Empty", "content": "   "},
        "not a doc",
    ]}))
    assert [d["doc_id"] for d in load_docs(str(path))] == ["D-1"]


def test_no_documents_refuses_instead_of_crashing():
    result = Retriever([], Settings(embeddings_enabled=False)).ask("How do I reset my password?")
    assert not result.answered and result.reason == "no_documents"
