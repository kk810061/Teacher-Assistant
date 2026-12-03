"""Turn PDF page text into unit/topic-aware chunks with page ranges."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_ROMAN = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}
# "3.2 Normalisation", "2.1.4 Something"
_NUMBERED_TOPIC = re.compile(r"^\s*(\d+(?:\.\d+)+)\s+([A-Z].{2,80})$")


def roman_to_int(s: str) -> int | None:
    s = s.lower()
    if not s or any(c not in _ROMAN for c in s):
        return None
    total = 0
    for i, c in enumerate(s):
        v = _ROMAN[c]
        total += -v if i + 1 < len(s) and _ROMAN[s[i + 1]] > v else v
    return total


def normalize_unit(token: str) -> str:
    token = token.strip()
    if token.isdigit():
        return str(int(token))
    n = roman_to_int(token)
    return str(n) if n else token.upper()


@dataclass
class Paragraph:
    text: str
    page: int
    unit: str
    topic: str

    @property
    def words(self) -> int:
        return len(self.text.split())


@dataclass
class Chunk:
    source_file: str
    index: int
    text: str
    unit: str
    topic: str
    page_start: int
    page_end: int
    topics: list[str] = field(default_factory=list)

    @property
    def id(self) -> str:
        return f"{self.source_file}::{self.index:04d}"

    @property
    def embed_text(self) -> str:
        """Text used for the embedding: a small header improves topical matching."""
        head = []
        if self.unit:
            head.append(f"Unit {self.unit}")
        if self.topic:
            head.append(self.topic)
        return (" - ".join(head) + "\n" + self.text) if head else self.text

    def metadata(self) -> dict:
        # Chroma metadata values must be str/int/float/bool (no None).
        return {
            "source_file": self.source_file,
            "unit": self.unit,
            "topic": self.topic,
            "topics": "; ".join(self.topics),
            "page_start": self.page_start,
            "page_end": self.page_end,
        }


def _is_topic_heading(line: str) -> str | None:
    m = _NUMBERED_TOPIC.match(line)
    if m:
        return f"{m.group(1)} {m.group(2).strip()}"
    words = line.split()
    # Short ALL-CAPS line without sentence punctuation, e.g. "NORMALIZATION"
    if 1 <= len(words) <= 8 and line.isupper() and not line.rstrip().endswith((".", ",", ";")):
        letters = sum(c.isalpha() for c in line)
        if letters >= 4:
            return line.strip().title()
    return None


def pages_to_paragraphs(pages: list[tuple[int, str]], unit_regex: str) -> list[Paragraph]:
    """Split page text into paragraphs tagged with the current unit and topic."""
    unit_re = re.compile(unit_regex, re.IGNORECASE)
    unit, topic = "", ""
    paragraphs: list[Paragraph] = []

    for page_no, text in pages:
        buf: list[str] = []

        def flush():
            if buf:
                joined = " ".join(" ".join(buf).split())
                if joined:
                    paragraphs.append(Paragraph(joined, page_no, unit, topic))
                buf.clear()

        for raw in text.splitlines():
            line = raw.strip()
            if not line:
                flush()
                continue
            m = unit_re.match(line)
            if m:
                flush()
                unit = normalize_unit(m.group(1))
                rest = line[m.end():].strip(" -–:.")
                topic = rest.title() if rest.isupper() else rest
                continue
            heading = _is_topic_heading(line)
            if heading:
                flush()
                topic = heading
                continue
            buf.append(line)
            # Lines ending a sentence near the end of a short line usually close a paragraph.
            if line.endswith((".", "?", ":")) and len(line) < 60:
                flush()
        flush()
    return paragraphs


def chunk_paragraphs(
    paragraphs: list[Paragraph],
    source_file: str,
    max_words: int = 450,
    overlap_words: int = 70,
) -> list[Chunk]:
    """Greedily pack paragraphs into chunks; never cross a unit boundary.

    Overlap carries trailing paragraphs (up to overlap_words) into the next chunk
    of the same unit. Paragraphs longer than max_words are split by words.
    """
    pieces: list[Paragraph] = []
    for p in paragraphs:
        words = p.text.split()
        if len(words) <= max_words:
            pieces.append(p)
            continue
        step = max(1, max_words - overlap_words)
        for i in range(0, len(words), step):
            pieces.append(Paragraph(" ".join(words[i : i + max_words]), p.page, p.unit, p.topic))
            if i + max_words >= len(words):
                break

    chunks: list[Chunk] = []
    current: list[Paragraph] = []

    def emit():
        if not current:
            return
        topics = list(dict.fromkeys(p.topic for p in current if p.topic))
        chunks.append(
            Chunk(
                source_file=source_file,
                index=len(chunks),
                text="\n\n".join(p.text for p in current),
                unit=current[0].unit,
                topic=topics[0] if topics else "",
                topics=topics,
                page_start=min(p.page for p in current),
                page_end=max(p.page for p in current),
            )
        )

    for p in pieces:
        if current and p.unit != current[0].unit:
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
