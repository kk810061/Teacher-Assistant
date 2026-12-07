"""Typeset a Paper into the school's Word template (docxtpl).

The header fields fill placeholders made by make_template.py; the questions are built as a
sub-document in the template's style: Times New Roman 12, hanging-indent numbers, marks on the
right, options laid out across the line when they are short.
"""
from __future__ import annotations

import datetime as dt
import io
from pathlib import Path

from docx.enum.text import WD_TAB_ALIGNMENT
from docx.shared import Cm, Pt, RGBColor
from docxtpl import DocxTemplate

from .make_template import TEMPLATE, _text_width
from .schema import Paper, Question, normalise_exam

FONT = "Times New Roman"
SIZE = Pt(12)
NUM_INDENT = Cm(0.9)    # question text starts here; the number hangs to its left
PART_INDENT = Cm(1.7)   # sub-parts (a), (b)
SHORT_OPTION = 14       # characters: all four options on one line
MEDIUM_OPTION = 38      # two per line


def _num(x: float | None) -> str:
    return "" if x is None else f"{x:g}"


def academic_year(today: dt.date | None = None) -> str:
    """Indian school sessions start in April: Dec 2026 -> "2026-2027"."""
    today = today or dt.date.today()
    start = today.year if today.month >= 4 else today.year - 1
    return f"{start}-{start + 1}"


def exam_line(exam: str | None) -> str:
    exam = normalise_exam((exam or "").strip()) or ""
    if exam and "20" not in exam:  # no session given: add the current one, as the school file does
        exam = f"{exam} ({academic_year()})"
    return exam


class _Body:
    """Adds paragraphs to the sub-document with the paper's fonts and tab stops."""

    def __init__(self, sub, width: int):
        self.sub = sub
        self.width = width

    def para(self, *, indent=0, hanging=0, before=0, after=0, keep_next=False):
        p = self.sub.add_paragraph()
        f = p.paragraph_format
        f.left_indent = indent
        f.first_line_indent = -hanging if hanging else 0
        f.space_before = Pt(before)
        f.space_after = Pt(after)
        f.keep_with_next = keep_next
        return p

    @staticmethod
    def text(p, s: str, *, bold=False, italic=False, grey=False):
        for i, line in enumerate(s.split("\n")):
            if i:
                p.add_run().add_break()
            r = p.add_run(line)
            r.font.name = FONT
            r.font.size = SIZE
            r.bold = bold
            r.italic = italic
            if grey:
                r.font.color.rgb = RGBColor(0x59, 0x59, 0x59)
            rpr = r._element.get_or_add_rPr()  # make the font apply to all scripts
            rpr.get_or_add_rFonts().set("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}cs", FONT)
        return p

    def right_tab(self, p):
        p.paragraph_format.tab_stops.add_tab_stop(self.width, WD_TAB_ALIGNMENT.RIGHT)


def _marks(m: float | None) -> str:
    return f"\t[{_num(m)}]" if m is not None else ""


def _options(b: _Body, q: Question):
    labels = "abcdefgh"
    opts = [f"({labels[i]}) {o.strip()}" for i, o in enumerate(q.options[:8])]
    longest = max(len(o) for o in q.options)
    per_line = 4 if longest <= SHORT_OPTION and len(opts) <= 4 else 2 if longest <= MEDIUM_OPTION else 1
    col = (b.width - NUM_INDENT) // per_line
    for i in range(0, len(opts), per_line):
        p = b.para(indent=NUM_INDENT, before=2)
        for k in range(1, per_line):
            p.paragraph_format.tab_stops.add_tab_stop(NUM_INDENT + col * k)
        b.text(p, "\t".join(opts[i:i + per_line]))


def _question(b: _Body, q: Question):
    p = b.para(indent=NUM_INDENT, hanging=NUM_INDENT, before=8,
               keep_next=bool(q.options or q.parts or q.has_figure))
    p.paragraph_format.tab_stops.add_tab_stop(NUM_INDENT)
    b.right_tab(p)
    whole = q.marks if q.marks is not None or not q.parts else None
    b.text(p, f"{q.number}.\t{q.text.strip()}{_marks(whole)}")
    if q.options:
        _options(b, q)
    for part in q.parts:
        pp = b.para(indent=PART_INDENT, hanging=Cm(0.8), before=3)
        pp.paragraph_format.tab_stops.add_tab_stop(PART_INDENT)
        b.right_tab(pp)
        label = part.label.strip().strip("()").strip(".")
        b.text(pp, f"({label})\t{part.text.strip()}{_marks(part.marks)}")
    if q.has_figure:
        page = f" from page {q.figure_page}" if q.figure_page else ""
        fp = b.para(indent=NUM_INDENT, before=4, after=54)  # room to paste the diagram
        b.text(fp, f"[Figure: paste the diagram{page} here]", italic=True, grey=True)


def build_body(tpl: DocxTemplate, paper: Paper, width: int):
    b = _Body(tpl.new_subdoc(), width)
    for s in paper.sections:
        head = b.para(before=12, after=2, keep_next=True)
        head.paragraph_format.tab_stops.add_tab_stop(width // 2, WD_TAB_ALIGNMENT.CENTER)
        b.right_tab(head)
        note = f"\t({s.marks_note.strip()})" if s.marks_note.strip() else ""
        b.text(head, f"\t{(s.title or '').strip().upper()}{note}", bold=True)
        if s.instruction.strip():
            b.text(b.para(before=4, keep_next=True), s.instruction.strip(), bold=True)
        for q in s.questions:
            _question(b, q)
    return b.sub


def render_docx(paper: Paper, template: Path = TEMPLATE) -> bytes:
    tpl = DocxTemplate(str(template))
    h = paper.header
    total = paper.total_marks()
    context = {
        "exam": exam_line(h.exam),
        "subject": (h.subject or "").strip().upper(),
        "grade": (h.grade or "").strip(),
        "date": (h.date or "").strip(),
        "max_marks": _num(h.max_marks if h.max_marks is not None else total),
        "duration": (h.duration or "").strip(),
        "body": build_body(tpl, paper, _text_width(tpl.get_docx())),
    }
    tpl.render(context, autoescape=True)
    out = io.BytesIO()
    tpl.save(out)
    return out.getvalue()


def file_name(paper: Paper) -> str:
    h = paper.header
    bits = [normalise_exam(h.exam) or "Question paper", f"Class {h.grade}" if h.grade else "", h.subject or ""]
    name = "_".join(b.strip() for b in bits if b and b.strip())
    return "".join(c if c.isalnum() or c in " -_()" else "_" for c in name).replace(" ", "_") + ".docx"
