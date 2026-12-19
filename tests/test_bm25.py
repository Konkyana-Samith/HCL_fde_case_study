import pytest

from app.bm25 import BM25
from app.text import tokenize


def test_shorter_chunk_wins_when_matches_are_equal():
    short = ["password"] + ["filler"] * 3
    long = ["password"] + ["other"] * 20
    bm = BM25([short, long, ["unrelated"]])
    s_short, s_long, _ = bm.scores(["password"])
    assert s_short > s_long


def test_b_zero_ignores_length():
    bm = BM25([["password", "a"], ["password"] + ["b"] * 30, ["x"]], b=0.0)
    s1, s2, _ = bm.scores(["password"])
    assert s1 == pytest.approx(s2)


def test_term_frequency_saturates():
    bm = BM25([["reset"] * 1 + ["x"] * 9, ["reset"] * 10, ["y"] * 10])
    once, ten, _ = bm.scores(["reset"])
    assert ten < once * 3


def test_rare_terms_weigh_more():
    bm = BM25([["common", "rare"], ["common"], ["common"], ["other"]])
    assert bm.idf["rare"] > bm.idf["common"]


@pytest.mark.parametrize(
    "a,b",
    [("expires", "expire"), ("expired", "expire"), ("links", "link"), ("resetting", "reset"), ("limited", "limits")],
)
def test_stemming_matches_word_forms(a, b):
    assert tokenize(a) == tokenize(b)


def test_product_name_and_stopwords_are_ignored():
    assert tokenize("Can I connect Solstice to Salesforce?") == ["connect", "salesforc"]
