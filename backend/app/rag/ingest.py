"""Admin CLI: ingest syllabus PDFs into the vector store.

Usage (from the backend/ folder):
    python -m app.rag.ingest                 # all PDFs in data/syllabus/
    python -m app.rag.ingest path/to/file.pdf --dry-run
"""
from __future__ import annotations

import argparse
import logging
from pathlib import Path

from ..config import get_settings
from .chunking import Chunk, chunk_paragraphs, pages_to_paragraphs

log = logging.getLogger("ingest")


def read_pdf_pages(path: Path) -> list[tuple[int, str]]:
    import fitz  # pymupdf

    with fitz.open(path) as doc:
        return [(i + 1, page.get_text("text")) for i, page in enumerate(doc)]


def chunk_pdf(path: Path) -> list[Chunk]:
    s = get_settings()
    pages = read_pdf_pages(path)
    if not any(t.strip() for _, t in pages):
        log.warning("%s has no extractable text (scanned PDF? OCR not supported yet)", path.name)
        return []
    paragraphs = pages_to_paragraphs(pages, s.unit_heading_regex)
    return chunk_paragraphs(paragraphs, path.name, s.chunk_max_words, s.chunk_overlap_words)


def ingest_files(paths: list[Path], *, dry_run: bool = False) -> dict[str, int]:
    from .embeddings import get_embedder
    from .store import get_store

    summary: dict[str, int] = {}
    store = None if dry_run else get_store()
    embedder = None if dry_run else get_embedder()
    for path in paths:
        chunks = chunk_pdf(path)
        summary[path.name] = len(chunks)
        units = sorted({c.unit for c in chunks if c.unit})
        log.info("%s: %d chunks, units=%s", path.name, len(chunks), units or "none detected")
        if dry_run or not chunks:
            for c in chunks[:5] if dry_run else []:
                log.info("  [%s] unit=%s topic=%r pages=%d-%d words=%d",
                         c.id, c.unit, c.topic, c.page_start, c.page_end, len(c.text.split()))
            continue
        vecs = embedder.embed_documents([c.embed_text for c in chunks])
        store.delete_source(path.name)  # re-ingest replaces old chunks for this file
        store.upsert(chunks, vecs)
    if store is not None:
        log.info("Collection now holds %d chunks", store.count())
    return summary


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paths", nargs="*", type=Path, help="PDF files or folders (default: data/syllabus)")
    parser.add_argument("--dry-run", action="store_true", help="chunk only, print a preview, store nothing")
    args = parser.parse_args(argv)

    targets = args.paths or [get_settings().syllabus_dir]
    files: list[Path] = []
    for t in targets:
        files.extend(sorted(t.glob("*.pdf")) if t.is_dir() else [t])
    if not files:
        parser.error(f"no PDFs found in {', '.join(map(str, targets))}")
    ingest_files(files, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
