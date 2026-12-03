"""Admin CLI: ingest textbook chapter PDFs into the vector store.

Folder layout (one folder per book, one PDF per chapter):
    data/syllabus/Class 6/fegp101.pdf
    data/syllabus/Class 7 part 1/gegp101.pdf
Class and part are read from the folder name. Front-matter files matching
SYLLABUS_SKIP_GLOB (default "*ps.pdf") are skipped.

Optional per-book overrides in <book folder>/book.json:
    {"grade": "7", "part": "1", "skip": ["gegp1ps.pdf"],
     "chapter_titles": {"gegp101.pdf": "Large Numbers Around Us"}}

Usage (from the backend/ folder):
    python -m app.rag.ingest --dry-run      # show detected chapters, store nothing
    python -m app.rag.ingest                # ingest everything under data/syllabus
    python -m app.rag.ingest --reset        # drop the collection first (after layout changes)
    python -m app.rag.ingest "data/syllabus/Class 6"   # one book only
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import logging
import sys
from dataclasses import dataclass
from pathlib import Path

from ..config import get_settings
from .chunking import (
    BookInfo,
    Chunk,
    chunk_paragraphs,
    clean_pages,
    detect_chapter,
    doc_to_paragraphs,
    parse_book_name,
)

log = logging.getLogger("ingest")


@dataclass
class BookDir:
    path: Path
    info: BookInfo
    skip: set[str]
    chapter_titles: dict[str, str]


def load_book(path: Path) -> BookDir:
    info = parse_book_name(path.name)
    skip: set[str] = set()
    titles: dict[str, str] = {}
    cfg_path = path / "book.json"
    if cfg_path.exists():
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        info.grade = str(cfg.get("grade", info.grade))
        info.part = str(cfg.get("part", info.part))
        skip = set(cfg.get("skip", []))
        titles = dict(cfg.get("chapter_titles", {}))
    return BookDir(path, info, skip, titles)


def read_pdf_pages(path: Path) -> list[str]:
    import pymupdf

    with pymupdf.open(path) as doc:
        return [page.get_text("text") for page in doc]


def chunk_pdf(path: Path, book: BookDir, root: Path) -> list[Chunk]:
    s = get_settings()
    raw = read_pdf_pages(path)
    if not any(t.strip() for t in raw):
        log.warning("  %s: no extractable text (scanned PDF? OCR not supported), skipped", path.name)
        return []
    doc = clean_pages(raw)
    chapter = detect_chapter(doc, path.name, book.chapter_titles.get(path.name, ""))
    paragraphs = doc_to_paragraphs(doc, chapter.number)
    rel = path.relative_to(root).as_posix() if path.is_relative_to(root) else path.name
    return chunk_paragraphs(
        paragraphs, source_file=rel, book=book.info, chapter=chapter,
        max_words=s.chunk_max_words, overlap_words=s.chunk_overlap_words,
    )


def discover(targets: list[Path], root: Path) -> list[tuple[BookDir, list[Path]]]:
    """Find book folders (folders that directly contain PDFs) under the targets."""
    skip_glob = get_settings().syllabus_skip_glob
    folders: list[Path] = []
    for t in targets:
        if t.is_file():
            folders.append(t.parent)
        else:
            folders.extend(sorted({p.parent for p in t.rglob("*.pdf")}))
    result = []
    for folder in dict.fromkeys(folders):
        book = load_book(folder)
        pdfs = [
            p for p in sorted(folder.glob("*.pdf"))
            if p.name not in book.skip and not (skip_glob and fnmatch.fnmatch(p.name.lower(), skip_glob.lower()))
        ]
        explicit = [t for t in targets if t.is_file() and t.parent == folder]
        if explicit:
            pdfs = explicit
        if pdfs:
            result.append((book, pdfs))
    return result


def ingest(targets: list[Path], *, dry_run: bool = False, reset: bool = False) -> dict[str, int]:
    from .embeddings import get_embedder
    from .store import get_store

    root = get_settings().syllabus_dir.resolve()
    books = discover([t.resolve() for t in targets], root)
    store = None if dry_run else get_store()
    if reset and store is not None:
        store.reset()
        log.info("Collection reset")
    embedder = None if dry_run else get_embedder()

    summary: dict[str, int] = {}
    for book, pdfs in books:
        if not book.info.grade:
            log.warning("Folder %r: no class/grade in its name (e.g. 'Class 7 part 1') "
                        "and no book.json; chunks will have an empty class", book.path.name)
        log.info("\n%s  (class=%s part=%s, %d chapter files)",
                 book.info.label, book.info.grade or "?", book.info.part or "-", len(pdfs))
        for pdf in pdfs:
            chunks = chunk_pdf(pdf, book, root)
            summary[f"{book.path.name}/{pdf.name}"] = len(chunks)
            if not chunks:
                continue
            c0 = chunks[0]
            body = [c for c in chunks if not c.appendix]
            pages = f"pp.{min(c.page_start for c in body)}-{max(c.page_end for c in body)}" if body else "-"
            extra = sum(c.appendix for c in chunks)
            if extra:
                pages += f" + {chunks[-1].section.lower()}"
            n_sections = len({s for c in chunks for s in c.sections})
            log.info("  %-12s ch %-4s %-38s %-22s %3d chunks %2d sections",
                     pdf.name, c0.chapter_key, c0.chapter.title[:38], pages, len(chunks), n_sections)
            if dry_run:
                continue
            vecs = embedder.embed_documents([c.embed_text for c in chunks])
            store.delete_source(c0.source_file)  # re-ingest replaces this file's old chunks
            store.upsert(chunks, vecs)
    total = sum(summary.values())
    log.info("\n%d files, %d chunks%s", len(summary), total,
             "" if dry_run else f"; collection now holds {store.count()} chunks")
    return summary


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paths", nargs="*", type=Path, help="book folders or PDFs (default: data/syllabus)")
    parser.add_argument("--dry-run", action="store_true", help="detect and chunk only; store nothing")
    parser.add_argument("--reset", action="store_true", help="delete all stored chunks before ingesting")
    args = parser.parse_args(argv)
    targets = args.paths or [get_settings().syllabus_dir]
    if not any(t.exists() for t in targets):
        parser.error(f"not found: {', '.join(map(str, targets))}")
    if not ingest(targets, dry_run=args.dry_run, reset=args.reset):
        parser.error("no chapter PDFs found")


if __name__ == "__main__":
    main()
