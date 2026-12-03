"""Turn textbook chapter PDFs into clean, chapter/section-aware chunks.

Layout assumptions (checked against the NCERT Ganita Prakash books, but kept generic):
- one PDF per chapter, grouped in one folder per book ("Class 7 part 1");
- running headers/footers repeat on many pages (book name, chapter title, "Reprint ...");
- printed page numbers sit in the header/footer zone and differ from the PDF page index;
- sections are numbered "<chapter>.<n> Title".
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_PAGE_NO = re.compile(r"^\d{1,3}$")
_SECTION = re.compile(r"^(\d{1,2})\.(\d{1,2})\s+(\S.{1,90})$")
_EDGE = 3  # lines at the top/bottom of a page treated as header/footer zone
_YEAR = re.compile(r"\b(19|20)\d{2}\b")
_SMALL_WORDS = {"a", "an", "and", "as", "at", "but", "by", "for", "in", "of", "on", "or", "the", "to", "with"}


def roman_to_int(s: str) -> int | None:
    vals = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}
    s = s.lower()
    if not s or any(c not in vals for c in s):
        return None
    total = 0
    for i, c in enumerate(s):
        v = vals[c]
        total += -v if i + 1 < len(s) and vals[s[i + 1]] > v else v
    return total


# ---------------------------------------------------------------------------
# Book (folder) level
# ---------------------------------------------------------------------------
@dataclass
class BookInfo:
    name: str  # folder name, e.g. "Class 7 part 1"
    grade: str = ""  # "7"
    part: str = ""  # "1" or ""

    @property
    def label(self) -> str:
        bits = [f"Class {self.grade}" if self.grade else self.name]
        if self.part:
            bits.append(f"Part {self.part}")
        return " ".join(bits)


def parse_book_name(name: str) -> BookInfo:
    grade = re.search(r"(?:class|grade|std)\.?\s*[-_]?\s*(\d{1,2})", name, re.I)
    part = re.search(r"part\s*[-_–]?\s*(\d+|[ivx]+)\b", name, re.I)
    part_val = ""
    if part:
        p = part.group(1)
        part_val = p if p.isdigit() else str(roman_to_int(p) or p)
    return BookInfo(name=name, grade=grade.group(1) if grade else "", part=part_val)


# ---------------------------------------------------------------------------
# Page cleaning
# ---------------------------------------------------------------------------
@dataclass
class CleanPage:
    pdf_page: int  # 1-based index in the PDF
    printed_page: int  # number printed on the page; 0 for appendix pages
    lines: list[str]
    appendix: bool = False  # pages appended after the chapter body (e.g. "CHAPTER 2 — SOLUTIONS")


@dataclass
class CleanDoc:
    pages: list[CleanPage]
    header_title: str  # chapter title taken from the running header, "" if none
    boilerplate: set[str] = field(default_factory=set)
    appendix_label: str = ""  # "Solutions" / "Appendix" when appendix pages exist


def _norm(line: str) -> str:
    return " ".join(line.lower().split())


def _split_lines(text: str) -> list[str]:
    return [ln for ln in (" ".join(_CONTROL.sub(" ", raw).split()) for raw in text.splitlines()) if ln]


def _looks_like_appendix_start(lines: list[str], expected_page: int) -> bool:
    """Answer keys appended to chapters restart numbering ("1", "[1]") or cite book pages."""
    head, edge = lines[:4], lines[:_EDGE] + lines[-_EDGE:]
    if any(_PAGE_NO.match(x) and int(x) != expected_page for x in edge):
        return True
    return any(re.match(r"^\[\d{1,3}\]$", x) for x in head) or any(
        re.search(r"\b(solutions?|answers?|appendix|page no\b)", x, re.I) for x in head
    )


_ANSWER_MARKERS = re.compile(r"\b(solutions?|ans[:.]|answers?|page no\b)", re.I)


def clean_pages(raw_pages: list[str]) -> CleanDoc:
    pages = [_split_lines(t) for t in raw_pages]
    n = len(pages)

    # 1) Boilerplate: lines that recur in the header/footer zone of many pages.
    edge_counts: Counter[str] = Counter()
    for lines in pages:
        edge = set(_norm(x) for x in lines[:_EDGE] + lines[-_EDGE:])
        edge_counts.update(x for x in edge if not _PAGE_NO.match(x))
    threshold = max(3, int(n * 0.2))
    boilerplate = {x for x, c in edge_counts.items() if c >= threshold}

    # Chapter title = most frequent boilerplate line without "|" separators or years
    # (excludes "Ganita Prakash | Grade 6", "Reprint 2026-27"; keeps "Proportional Reasoning-1").
    header_title = ""
    title_candidates = [
        (c, x) for x, c in edge_counts.items()
        if x in boilerplate and "|" not in x and not _YEAR.search(x) and sum(c.isalpha() for c in x) > 3
    ]
    if title_candidates:
        best = max(title_candidates)[1]
        for lines in pages:  # recover original casing
            for ln in lines[:_EDGE] + lines[-_EDGE:]:
                if _norm(ln) == best:
                    header_title = ln
                    break
            if header_title:
                break

    # 2) Printed page numbers: find the dominant offset between printed and PDF numbers,
    #    which rejects stray digits (chapter numbers, figure labels) in the edge zone.
    offsets: Counter[int] = Counter()
    for i, lines in enumerate(pages):
        for ln in lines[:_EDGE] + lines[-_EDGE:]:
            if _PAGE_NO.match(ln):
                offsets[int(ln) - (i + 1)] += 1
    offset: int | None = None
    if offsets:
        off, count = offsets.most_common(1)[0]
        if count >= max(2, n // 4):
            offset = off

    # 3) Appendix: pages after the last numbered page (+1 for an unnumbered closing page)
    #    are add-ons such as answer keys; they get no printed page number.
    appendix_from = n
    if offset is not None:
        confirmed = [
            i for i, lines in enumerate(pages)
            if any(_PAGE_NO.match(x) and int(x) == i + 1 + offset for x in lines[:_EDGE] + lines[-_EDGE:])
        ]
        if confirmed:
            appendix_from = confirmed[-1] + 1
            # Allow one unnumbered closing page, unless it already looks like an add-on.
            if appendix_from < n and not _looks_like_appendix_start(
                pages[appendix_from], appendix_from + 1 + offset
            ):
                appendix_from += 1
            appendix_from = min(n, appendix_from)
    appendix_label = ""
    if appendix_from < n:
        tail_text = " ".join(" ".join(p) for p in pages[appendix_from:])
        appendix_label = "Solutions" if len(_ANSWER_MARKERS.findall(tail_text)) >= 2 else "Appendix"

    cleaned: list[CleanPage] = []
    for i, lines in enumerate(pages):
        appendix = i >= appendix_from
        printed = 0 if appendix else i + 1 + (offset or 0)
        keep = []
        for j, ln in enumerate(lines):
            in_edge = j < _EDGE or j >= len(lines) - _EDGE
            norm = _norm(ln)
            if norm in boilerplate:
                continue
            if in_edge and _PAGE_NO.match(ln) and int(ln) == printed:
                continue
            if appendix and re.match(r"^chapter\s+\d+\s*[—–-]\s*solutions?$", norm):
                continue
            if sum(c.isalnum() for c in ln) < 3:  # figure labels like "P", "Z", "m"
                continue
            keep.append(ln)
        cleaned.append(CleanPage(pdf_page=i + 1, printed_page=printed, lines=keep, appendix=appendix))
    return CleanDoc(pages=cleaned, header_title=header_title, boilerplate=boilerplate,
                    appendix_label=appendix_label)


# ---------------------------------------------------------------------------
# Chapter detection
# ---------------------------------------------------------------------------
@dataclass
class ChapterInfo:
    number: int | None
    title: str


def _title_case(s: str) -> str:
    """'PERIMETER AND AREA' -> 'Perimeter and Area'; mixed-case input is kept as is."""
    if not s.isupper():
        return s
    words = s.lower().split()
    return " ".join(
        w if (i and w in _SMALL_WORDS) else w[:1].upper() + w[1:] for i, w in enumerate(words)
    )


def detect_chapter(doc: CleanDoc, filename: str, title_override: str = "") -> ChapterInfo:
    # Number: the most common major number among "N.M Heading" lines.
    majors: Counter[int] = Counter()
    for p in doc.pages:
        for ln in p.lines:
            m = _SECTION.match(ln)
            if m:
                majors[int(m.group(1))] += 1
    number = majors.most_common(1)[0][0] if majors else None
    if number is None:
        m = re.search(r"(\d{1,2})\.pdf$", filename, re.I)
        number = int(m.group(1)) if m else None

    title = title_override or _title_case(doc.header_title)
    if not title and doc.pages:
        # Fallback: leading ALL-CAPS lines of the first page ("PATTERNS IN", "MATHEMATICS").
        caps = []
        for ln in doc.pages[0].lines[:6]:
            if ln.isupper() and not ln.isdigit():
                caps.append(ln)
            elif caps:
                break
        title = _title_case(" ".join(caps))
    return ChapterInfo(number=number, title=title or (f"Chapter {number}" if number else filename))


# ---------------------------------------------------------------------------
# Paragraphs and chunks
# ---------------------------------------------------------------------------
@dataclass
class Paragraph:
    text: str
    page: int  # printed page (0 in appendix)
    pdf_page: int
    section: str
    appendix: bool = False

    @property
    def words(self) -> int:
        return len(self.text.split())


def doc_to_paragraphs(doc: CleanDoc, chapter_no: int | None) -> list[Paragraph]:
    section = ""
    out: list[Paragraph] = []
    for page in doc.pages:
        buf: list[str] = []
        if page.appendix:
            section = doc.appendix_label

        def flush():
            if buf:
                out.append(Paragraph(" ".join(buf), page.printed_page, page.pdf_page, section, page.appendix))
                buf.clear()

        for ln in page.lines:
            # Opening-page title fragments ("LINES AND", "ANGLES") are already in the metadata.
            if page.pdf_page == 1 and ln.isupper() and len(ln.split()) <= 6:
                continue
            m = _SECTION.match(ln)
            if m and not page.appendix and (chapter_no is None or int(m.group(1)) == chapter_no):
                flush()
                section = f"{m.group(1)}.{m.group(2)} {m.group(3).strip()}"
                continue
            buf.append(ln)
            if ln.endswith((".", "?", "!", ":")) and len(ln) < 60:
                flush()
        flush()  # paragraphs don't cross pages, so page citations stay exact
    return out


@dataclass
class Chunk:
    source_file: str  # path relative to the syllabus folder, e.g. "Class 6/fegp102.pdf"
    index: int
    text: str
    book: BookInfo
    chapter: ChapterInfo
    section: str
    page_start: int
    page_end: int
    pdf_page_start: int
    pdf_page_end: int
    sections: list[str] = field(default_factory=list)
    appendix: bool = False

    @property
    def id(self) -> str:
        return f"{self.source_file}::{self.index:04d}"

    @property
    def chapter_key(self) -> str:
        """Unique within a grade: "3" or, for multi-part books, "2.3" (part 2, chapter 3)."""
        no = self.chapter.number if self.chapter.number is not None else 0
        return f"{self.book.part}.{no}" if self.book.part else str(no)

    @property
    def embed_text(self) -> str:
        head = f"{self.book.label} Mathematics, Chapter {self.chapter.number}: {self.chapter.title}"
        if self.section:
            head += f" - {self.section}"
        return f"{head}\n{self.text}"

    def metadata(self) -> dict:
        # Chroma metadata values must be str/int/float/bool (no None).
        return {
            "source_file": self.source_file,
            "book": self.book.label,
            "grade": self.book.grade,
            "part": self.book.part,
            "chapter": self.chapter_key,
            "chapter_no": self.chapter.number or 0,
            "chapter_title": self.chapter.title,
            "section": self.section,
            "sections": "; ".join(self.sections),
            "page_start": self.page_start,
            "page_end": self.page_end,
            "pdf_page_start": self.pdf_page_start,
            "pdf_page_end": self.pdf_page_end,
            "appendix": self.appendix,
        }


def chunk_paragraphs(
    paragraphs: list[Paragraph],
    *,
    source_file: str,
    book: BookInfo,
    chapter: ChapterInfo,
    max_words: int = 450,
    overlap_words: int = 70,
) -> list[Chunk]:
    """Greedily pack paragraphs into chunks of <= max_words.

    Overlap carries trailing paragraphs (up to overlap_words) into the next chunk.
    Paragraphs longer than max_words are split by words.
    """
    pieces: list[Paragraph] = []
    for p in paragraphs:
        words = p.text.split()
        if len(words) <= max_words:
            pieces.append(p)
            continue
        step = max(1, max_words - overlap_words)
        for i in range(0, len(words), step):
            pieces.append(Paragraph(" ".join(words[i: i + max_words]), p.page, p.pdf_page, p.section, p.appendix))
            if i + max_words >= len(words):
                break

    chunks: list[Chunk] = []
    current: list[Paragraph] = []

    def emit():
        if not current:
            return
        sections = list(dict.fromkeys(p.section for p in current if p.section))
        chunks.append(Chunk(
            source_file=source_file,
            index=len(chunks),
            text="\n\n".join(p.text for p in current),
            book=book,
            chapter=chapter,
            section=sections[0] if sections else "",
            sections=sections,
            page_start=min(p.page for p in current),
            page_end=max(p.page for p in current),
            appendix=current[0].appendix,
            pdf_page_start=min(p.pdf_page for p in current),
            pdf_page_end=max(p.pdf_page for p in current),
        ))

    for p in pieces:
        if current and p.appendix != current[0].appendix:  # body and appendix never share a chunk
            emit()
            current = []
        size = sum(x.words for x in current)
        if current and size + p.words > max_words:
            emit()
            tail: list[Paragraph] = []
            carried = 0
            for prev in reversed(current):
                if carried + prev.words > overlap_words:
                    break
                tail.insert(0, prev)
                carried += prev.words
            current = tail
        current.append(p)
    emit()
    return chunks
