"""Local sentence-transformers embeddings (no API quota)."""
from __future__ import annotations

import threading

from ..config import get_settings

# BGE models are trained with an instruction prefix for queries (not for documents).
_BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


class Embedder:
    def __init__(self, model_name: str):
        from sentence_transformers import SentenceTransformer

        self.model_name = model_name
        self._model = SentenceTransformer(model_name, device="cpu")
        self._lock = threading.Lock()
        self._query_prefix = _BGE_QUERY_PREFIX if "bge" in model_name.lower() else ""

    def embed_documents(self, texts: list[str], batch_size: int = 32) -> list[list[float]]:
        with self._lock:
            vecs = self._model.encode(
                texts, batch_size=batch_size, normalize_embeddings=True, show_progress_bar=len(texts) > 64
            )
        return vecs.tolist()

    def embed_query(self, text: str) -> list[float]:
        with self._lock:
            vec = self._model.encode([self._query_prefix + text], normalize_embeddings=True)
        return vec[0].tolist()


_embedder = None
_embedder_lock = threading.Lock()


def get_embedder() -> Embedder:
    """Thread-safe singleton (startup warm-up and first request may race)."""
    global _embedder
    with _embedder_lock:
        if _embedder is None:
            _embedder = Embedder(get_settings().embedding_model)
        return _embedder
