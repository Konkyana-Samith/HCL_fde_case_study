import re
from dataclasses import dataclass

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    doc_id: str
    title: str
    sentences: tuple[str, ...]

    @property
    def text(self) -> str:
        return " ".join(self.sentences)


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_END.split(text.strip()) if s.strip()]


def chunk_doc(doc: dict, whole_doc_max_words: int = 80, window: int = 3, overlap: int = 1) -> list[Chunk]:
    sentences = split_sentences(doc["content"])
    if len(doc["content"].split()) <= whole_doc_max_words or len(sentences) <= window:
        groups = [sentences]
    else:
        step = window - overlap
        groups = []
        for start in range(0, len(sentences), step):
            groups.append(sentences[start : start + window])
            if start + window >= len(sentences):
                break
    return [Chunk(f"{doc['doc_id']}#{i}", doc["doc_id"], doc["title"], tuple(g)) for i, g in enumerate(groups)]
