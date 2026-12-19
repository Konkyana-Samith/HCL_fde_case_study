from app.chunker import chunk_doc, split_sentences


def test_no_sentence_is_dropped(docs):
    for doc in docs:
        chunks = chunk_doc(doc)
        covered = {s for c in chunks for s in c.sentences}
        assert covered == set(split_sentences(doc["content"])), doc["doc_id"]


def test_short_docs_stay_whole(docs):
    short = [d for d in docs if len(d["content"].split()) <= 80]
    assert {d["doc_id"] for d in short} == {"D-02", "D-04", "D-05"}
    for doc in short:
        assert len(chunk_doc(doc)) == 1


def test_long_docs_split_with_overlap(docs):
    d01 = next(d for d in docs if d["doc_id"] == "D-01")
    chunks = chunk_doc(d01, window=3, overlap=1)
    assert len(chunks) == 3
    assert chunks[0].sentences[-1] == chunks[1].sentences[0]


def test_answers_that_starter_chunker_dropped_are_kept(docs):
    text = " ".join(c.text for d in docs for c in chunk_doc(d))
    for fact in ("15 minutes", "10,000 rows", "60 requests per minute"):
        assert fact in text


def test_question_mark_inside_quotes_does_not_split():
    assert len(split_sentences("Click 'Forgot password?' on the login screen. Then wait.")) == 2
