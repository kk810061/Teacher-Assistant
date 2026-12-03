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
    book: str
    grade: str
    chapter: str  # key, e.g. "3" or "2.3"
    chapter_no: int
    chapter_title: str
    section: str
    page_start: int  # printed page; 0 for appendix (solutions) chunks
    page_end: int
    pdf_page_start: int
    pdf_page_end: int
    appendix: bool
    similarity: float

    @property
    def page_label(self) -> str:
        if self.appendix or not self.page_start:
            pdf = (f"PDF p.{self.pdf_page_start}" if self.pdf_page_start == self.pdf_page_end
                   else f"PDF pp.{self.pdf_page_start}-{self.pdf_page_end}")
            return f"{self.section or 'Appendix'}, {pdf}"
        return f"p.{self.page_start}" if self.page_start == self.page_end else f"pp.{self.page_start}-{self.page_end}"


def _hit(id_: str, doc: str, meta: dict, similarity: float) -> Hit:
    return Hit(
        id=id_,
        text=doc,
        source_file=str(meta.get("source_file", "")),
        book=str(meta.get("book", "")),
        grade=str(meta.get("grade", "")),
        chapter=str(meta.get("chapter", "")),
        chapter_no=int(meta.get("chapter_no", 0)),
        chapter_title=str(meta.get("chapter_title", "")),
        section=str(meta.get("section", "")),
        page_start=int(meta.get("page_start", 0)),
        page_end=int(meta.get("page_end", 0)),
        pdf_page_start=int(meta.get("pdf_page_start", 0)),
        pdf_page_end=int(meta.get("pdf_page_end", 0)),
        appendix=bool(meta.get("appendix", False)),
        similarity=similarity,
    )


def build_where(grade: str | None = None, chapter: str | None = None) -> dict | None:
    conds = [{"grade": grade}] if grade else []
    if chapter:
        conds.append({"chapter": chapter})
    if not conds:
        return None
    return conds[0] if len(conds) == 1 else {"$and": conds}


class VectorStore:
    def __init__(self, path: Path, collection: str):
        import chromadb
        from chromadb.config import Settings as ChromaSettings

        path.mkdir(parents=True, exist_ok=True)
        self._name = collection
        self._client = chromadb.PersistentClient(
            path=str(path), settings=ChromaSettings(anonymized_telemetry=False)
        )
        self._col = self._open()

    def _open(self):
        return self._client.get_or_create_collection(name=self._name, metadata={"hnsw:space": "cosine"})

    def count(self) -> int:
        return self._col.count()

    def reset(self) -> None:
        self._client.delete_collection(self._name)
        self._col = self._open()

    def delete_source(self, source_file: str) -> None:
        self._col.delete(where={"source_file": source_file})

    def upsert(self, chunks: list[Chunk], embeddings: list[list[float]], batch: int = 500) -> None:
        for i in range(0, len(chunks), batch):
            part = chunks[i: i + batch]
            self._col.upsert(
                ids=[c.id for c in part],
                documents=[c.text for c in part],
                metadatas=[c.metadata() for c in part],
                embeddings=embeddings[i: i + batch],
            )

    def query(self, embedding: list[float], k: int, *, grade: str | None = None,
              chapter: str | None = None) -> list[Hit]:
        if self.count() == 0:
            return []
        res = self._col.query(
            query_embeddings=[embedding],
            n_results=k,
            where=build_where(grade, chapter),
            include=["documents", "metadatas", "distances"],
        )
        return [
            _hit(id_, doc, meta, round(1.0 - float(dist), 4))  # cosine distance -> similarity
            for id_, doc, meta, dist in zip(
                res["ids"][0], res["documents"][0], res["metadatas"][0], res["distances"][0]
            )
        ]

    def catalog(self) -> list[dict]:
        """Classes -> chapters (with sections), for the UI filters."""
        if self.count() == 0:
            return []
        metas = self._col.get(include=["metadatas"])["metadatas"]
        grades: dict[str, dict[str, dict]] = {}
        for m in metas:
            g = str(m.get("grade", ""))
            key = str(m.get("chapter", ""))
            ch = grades.setdefault(g, {}).setdefault(key, {
                "key": key,
                "number": int(m.get("chapter_no", 0)),
                "part": str(m.get("part", "")),
                "title": str(m.get("chapter_title", "")),
                "book": str(m.get("book", "")),
                "sections": set(),
            })
            if not m.get("appendix"):
                ch["sections"].update(s.strip() for s in str(m.get("sections", "")).split(";") if s.strip())

        def section_key(s: str):
            num = s.split(" ", 1)[0].split(".")
            return [int(x) if x.isdigit() else 0 for x in num]

        out = []
        for g in sorted(grades, key=lambda x: (not x.isdigit(), int(x) if x.isdigit() else 0, x)):
            chapters = sorted(grades[g].values(), key=lambda c: (c["part"], c["number"]))
            for c in chapters:
                c["sections"] = sorted(c["sections"], key=section_key)
            out.append({"grade": g, "chapters": chapters})
        return out


_store: VectorStore | None = None
_store_lock = threading.Lock()


def get_store() -> VectorStore:
    """Thread-safe singleton (startup warm-up and first request may race)."""
    global _store
    with _store_lock:
        if _store is None:
            s = get_settings()
            _store = VectorStore(s.chroma_dir, s.rag_collection)
        return _store
