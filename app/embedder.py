import logging

import numpy as np

log = logging.getLogger("docs_qa")


class FastEmbedder:
    def __init__(self, model_name: str, cache_dir: str | None = None):
        from fastembed import TextEmbedding

        self._model = TextEmbedding(model_name=model_name, cache_dir=cache_dir)

    def embed(self, texts: list[str]) -> np.ndarray:
        vectors = np.array(list(self._model.embed(list(texts))), dtype=np.float32)
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        return vectors / np.clip(norms, 1e-12, None)


def load_embedder(settings):
    if not settings.embeddings_enabled:
        log.info("embeddings disabled by config; running keyword-only")
        return None
    try:
        return FastEmbedder(settings.embedding_model, settings.embedding_cache_dir)
    except Exception as exc:
        log.warning("embedding model failed to load (%s); running keyword-only", exc)
        return None
