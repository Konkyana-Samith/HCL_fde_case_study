import math
from collections import Counter


class BM25:
    def __init__(self, docs_tokens: list[list[str]], k1: float = 1.2, b: float = 0.75):
        self.k1, self.b = k1, b
        self.term_freqs = [Counter(tokens) for tokens in docs_tokens]
        self.lengths = [len(tokens) for tokens in docs_tokens]
        self.avg_length = sum(self.lengths) / len(self.lengths) if self.lengths else 0.0
        n = len(docs_tokens)
        doc_freq = Counter(term for tokens in docs_tokens for term in set(tokens))
        self.idf = {term: math.log(1 + (n - df + 0.5) / (df + 0.5)) for term, df in doc_freq.items()}

    def scores(self, query_tokens: list[str]) -> list[float]:
        terms = set(query_tokens)
        results = []
        for tf, length in zip(self.term_freqs, self.lengths):
            length_norm = self.k1 * (1 - self.b + self.b * length / self.avg_length)
            score = 0.0
            for term in terms:
                f = tf.get(term, 0)
                if f:
                    score += self.idf[term] * f * (self.k1 + 1) / (f + length_norm)
            results.append(score)
        return results
