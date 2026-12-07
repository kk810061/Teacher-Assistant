"""Automatic checks on a paper before it is typeset. Errors block the download; warnings don't."""
from __future__ import annotations

import re
from collections import Counter
from typing import Literal

from pydantic import BaseModel

from .schema import Paper, Question

# "5 × 3 = 15", "5x3=15 M", "(5*3 = 15 marks)"
_MARKS_NOTE = re.compile(r"(\d+)\s*[x×*]\s*(\d+(?:\.\d+)?)\s*=\s*(\d+(?:\.\d+)?)", re.IGNORECASE)


class Issue(BaseModel):
    level: Literal["error", "warning"]
    where: str      # "Header", "Section A", "Q 7"
    message: str


def _num(x: float) -> str:
    return f"{x:g}"


def _qname(q: Question) -> str:
    return f"Q {q.number}" if q.number else "A question without a number"


def check(paper: Paper) -> list[Issue]:
    issues: list[Issue] = []

    def err(where, msg):
        issues.append(Issue(level="error", where=where, message=msg))

    def warn(where, msg):
        issues.append(Issue(level="warning", where=where, message=msg))

    h = paper.header
    for field, label in (("exam", "Exam"), ("subject", "Subject"), ("grade", "Class"),
                         ("date", "Date"), ("duration", "Duration")):
        if not (getattr(h, field) or "").strip():
            warn("Header", f"{label} is empty.")

    questions = list(paper.questions())
    if not questions:
        err("Paper", "There are no questions.")
        return issues

    # marks
    missing = [q for q in questions if q.total_marks() is None]
    for q in missing:
        err(_qname(q), "Marks are missing.")
    total = paper.total_marks()
    if h.max_marks is None:
        warn("Header", "Max. Marks is empty; the paper will show the questions' total.")
    elif total is not None and abs(total - h.max_marks) > 1e-9:
        err("Header", f"Questions add up to {_num(total)} marks but Max. Marks is {_num(h.max_marks)}.")

    for s in paper.sections:
        name = s.title or "A section"
        if not s.questions:
            warn(name, "This section has no questions.")
        m = _MARKS_NOTE.search(s.marks_note or "")
        if m and s.questions:
            count, each, subtotal = int(m[1]), float(m[2]), float(m[3])
            if abs(count * each - subtotal) > 1e-9:
                warn(name, f"The marks note \"{s.marks_note}\" doesn't add up.")
            if count != len(s.questions):
                warn(name, f"The marks note says {count} questions but the section has {len(s.questions)}.")
            marks = [q.total_marks() for q in s.questions]
            if None not in marks and abs(sum(marks) - subtotal) > 1e-9:
                warn(name, f"Questions add up to {_num(sum(marks))} but the marks note says {_num(subtotal)}.")

    # numbering
    numbers = [q.number for q in questions]
    for n, c in Counter(numbers).items():
        if not n:
            err("Paper", f"{c} question(s) have no number.")
        elif c > 1:
            err(f"Q {n}", f"Question number {n} is used {c} times.")
    ints = [int(n) for n in numbers if n.isdigit()]
    if ints and len(ints) == len(numbers):
        expected = list(range(1, len(ints) + 1))
        if sorted(ints) == ints and ints != expected:
            gaps = sorted(set(range(1, max(ints) + 1)) - set(ints))
            if gaps:
                warn("Paper", "Question numbers skip " + ", ".join(map(str, gaps)) + ".")
        elif sorted(ints) != ints:
            warn("Paper", "Question numbers are out of order.")

    # per question
    for q in questions:
        if not q.text.strip() and not q.parts:
            err(_qname(q), "The question text is empty.")
        if q.kind == "mcq" and len(q.options) != 4:
            warn(_qname(q), f"Multiple-choice question has {len(q.options)} options instead of 4.")
        if any(not p.text.strip() for p in q.parts):
            warn(_qname(q), "A sub-part is empty.")
        if q.unclear or "[?]" in q.text or any("[?]" in o for o in q.options) \
                or any("[?]" in p.text for p in q.parts):
            guess = f" (best guess: {', '.join(q.unclear)})" if q.unclear else ""
            warn(_qname(q), f"Some words couldn't be read{guess}. Check them against the photo.")
        if q.has_figure:
            page = f" on page {q.figure_page}" if q.figure_page else ""
            warn(_qname(q), f"Has a figure{page}: paste the diagram into the Word file.")
    return issues


def has_errors(issues: list[Issue]) -> bool:
    return any(i.level == "error" for i in issues)
