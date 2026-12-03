"""Chroma vector store wrapper."""
from __future__ import annotations

import threading

from dataclasses import dataclass
from pathlib import Path

from ..config import get_settings
from .chunking import Chunk


@dataclass
class Hit:
    id: str
    text: str
    source_file: str
    unit: str
    topic: str
    page_start: int
    page_end: int
    similarity: float


class VectorStore:
    def __init__(self, path: Path, collection: str):
        import chromadb
        from chromadb.config import Settings as ChromaSettings

        path.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(
            path=str(path), settings=ChromaSettings(anonymized_telemetry=False)
        )
        self._col = self._client.get_or_create_collection(
            name=collection, metadata={"hnsw:space": "cosine"}
        )

    def count(self) -> int:
        return self._col.count()

    def delete_source(self, source_file: str) -> None:
        self._col.delete(where={"source_file": source_file})

    def upsert(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
        if not chunks:
            return
        self._col.upsert(
            ids=[c.id for c in chunks],
            documents=[c.text for c in chunks],
            metadatas=[c.metadata() for c in chunks],
            embeddings=embeddings,
        )

    def query(self, embedding: list[float], k: int, unit: str | None = None) -> list[Hit]:
        n = self.count()
        if n == 0:
            return []
        res = self._col.query(
            query_embeddings=[embedding],
            n_results=min(k, n),
            where={"unit": unit} if unit else None,
            include=["documents", "metadatas", "distances"],
        )
        hits = []
        for id_, doc, meta, dist in zip(
            res["ids"][0], res["documents"][0], res["metadatas"][0], res["distances"][0]
        ):
            hits.append(
                Hit(
                    id=id_,
                    text=doc,
                    source_file=str(meta.get("source_file", "")),
                    unit=str(meta.get("unit", "")),
                    topic=str(meta.get("topic", "")),
                    page_start=int(meta.get("page_start", 0)),
                    page_end=int(meta.get("page_end", 0)),
                    similarity=round(1.0 - float(dist), 4),  # cosine distance -> similarity
                )
            )
        return hits

    def list_units(self) -> list[dict]:
        """Units with their topics, for the UI filter."""
        if self.count() == 0:
            return []
        metas = self._col.get(include=["metadatas"])["metadatas"]
        units: dict[str, set[str]] = {}
        for m in metas:
            topics = str(m.get("topics") or m.get("topic", ""))
            units.setdefault(str(m.get("unit", "")), set()).update(t.strip() for t in topics.split(";"))

        def sort_key(u: str):
            return (0, int(u), "") if u.isdigit() else (1, 0, u)

        return [
            {"unit": u, "topics": sorted(t for t in topics if t)}
            for u, topics in sorted(units.items(), key=lambda kv: sort_key(kv[0]))
            if u
        ]


_store = None
_store_lock = threading.Lock()


def get_store() -> VectorStore:
    """Thread-safe singleton (startup warm-up and first request may race)."""
    global _store
    with _store_lock:
        if _store is None:
            s = get_settings()
            _store = VectorStore(s.chroma_dir, s.rag_collection)
        return _store
