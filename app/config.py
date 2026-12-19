import os
from dataclasses import dataclass, field


def _float(name: str, default: float) -> float:
    return float(os.environ.get(name, default))


def _int(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


@dataclass(frozen=True)
class Settings:
    docs_path: str = "data/docs.json"
    suggestions_path: str = "data/suggested_questions.json"
    unanswered_path: str = "data/unanswered.jsonl"
    embeddings_enabled: bool = True
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_cache_dir: str | None = ".models"
    whole_doc_max_words: int = 80
    chunk_window: int = 3
    chunk_overlap: int = 1
    bm25_k1: float = 1.2
    bm25_b: float = 0.75
    weight_bm25: float = 0.6
    weight_embedding: float = 0.4
    min_coverage: float = 0.6
    min_cosine: float = 0.35
    strong_cosine: float = 0.5
    rate_limit_per_minute: int = 30
    allowed_origins: list[str] = field(default_factory=list)
    support_email: str = "support@solstice.example"
    auth_users: str = ""
    audit_path: str = "data/audit.jsonl"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            docs_path=os.environ.get("DOCS_PATH", cls.docs_path),
            suggestions_path=os.environ.get("SUGGESTIONS_PATH", cls.suggestions_path),
            unanswered_path=os.environ.get("UNANSWERED_PATH", cls.unanswered_path),
            embeddings_enabled=os.environ.get("EMBEDDINGS_ENABLED", "true").lower() == "true",
            embedding_model=os.environ.get("EMBEDDING_MODEL", cls.embedding_model),
            embedding_cache_dir=os.environ.get("EMBEDDING_CACHE_DIR") or cls.embedding_cache_dir,
            whole_doc_max_words=_int("WHOLE_DOC_MAX_WORDS", cls.whole_doc_max_words),
            chunk_window=_int("CHUNK_WINDOW", cls.chunk_window),
            chunk_overlap=_int("CHUNK_OVERLAP", cls.chunk_overlap),
            bm25_k1=_float("BM25_K1", cls.bm25_k1),
            bm25_b=_float("BM25_B", cls.bm25_b),
            weight_bm25=_float("WEIGHT_BM25", cls.weight_bm25),
            weight_embedding=_float("WEIGHT_EMBEDDING", cls.weight_embedding),
            min_coverage=_float("MIN_COVERAGE", cls.min_coverage),
            min_cosine=_float("MIN_COSINE", cls.min_cosine),
            strong_cosine=_float("STRONG_COSINE", cls.strong_cosine),
            rate_limit_per_minute=_int("RATE_LIMIT_PER_MINUTE", cls.rate_limit_per_minute),
            allowed_origins=[o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "").split(",") if o.strip()],
            support_email=os.environ.get("SUPPORT_EMAIL", cls.support_email),
            auth_users=os.environ.get("AUTH_USERS", ""),
            audit_path=os.environ.get("AUDIT_PATH", cls.audit_path),
        )
