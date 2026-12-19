import sys
import zlib
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import Settings  # noqa: E402
from app.retriever import Retriever, load_docs  # noqa: E402


class FakeEmbedder:
    """Bag-of-words hashing: identical texts get cosine 1, unrelated texts get ~0."""

    def __init__(self, dim: int = 256):
        self.dim = dim

    def embed(self, texts):
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for i, text in enumerate(texts):
            for word in text.lower().split():
                out[i, zlib.crc32(word.encode()) % self.dim] += 1.0
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        return out / np.clip(norms, 1e-12, None)


@pytest.fixture(scope="session")
def docs():
    return load_docs(str(ROOT / "data/docs.json"))


@pytest.fixture(scope="session")
def keyword_retriever(docs):
    return Retriever(docs, Settings(embeddings_enabled=False))
