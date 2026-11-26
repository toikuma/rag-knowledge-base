import pickle
import re
import threading
from pathlib import Path
import jieba
from rank_bm25 import BM25Okapi
from .config import get_settings
from .models import Chunk


def tokenize(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text.lower())
    return [t for t in jieba.lcut(text) if t.strip()]


class BM25Index:
    def __init__(self):
        self.path = Path(get_settings().storage_dir) / "bm25"
        self.path.mkdir(parents=True, exist_ok=True)
        self.file = self.path / "index.pkl"
        self.lock = threading.Lock()
        self.bm25: BM25Okapi | None = None
        self.chunk_ids: list[str] = []
        self._load()

    def _load(self):
        if self.file.exists():
            with open(self.file, "rb") as f:
                data = pickle.load(f)
            self.chunk_ids = data["chunk_ids"]
            self.bm25 = BM25Okapi(data["corpus"])

    def rebuild(self, chunks: list[Chunk]):
        with self.lock:
            corpus = [tokenize(c.text) for c in chunks]
            self.chunk_ids = [c.chunk_id for c in chunks]
            self.bm25 = BM25Okapi(corpus) if corpus else None
            with open(self.file, "wb") as f:
                pickle.dump({"chunk_ids": self.chunk_ids, "corpus": corpus}, f)

    def search(self, query: str, top_k: int,
               allowed_ids: set[str] | None = None) -> list[tuple[str, float]]:
        if not self.bm25 or not self.chunk_ids:
            return []
        scores = self.bm25.get_scores(tokenize(query))
        ranked = sorted(enumerate(scores), key=lambda x: x[1], reverse=True)
        hits = []
        for idx, score in ranked:
            if score <= 0:
                break
            chunk_id = self.chunk_ids[idx]
            if allowed_ids is not None and chunk_id.split(":")[0] not in allowed_ids:
                continue
            hits.append((chunk_id, float(score)))
            if len(hits) >= top_k:
                break
        return hits


bm25_index = BM25Index()
