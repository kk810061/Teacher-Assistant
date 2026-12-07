"""Build the paper template from the school's Word header (run again if the school changes it).

    python -m app.paper.make_template "path/to/SASSS Exam Header 2026-27.docx"

Keeps the school's page set-up, fonts, rules and footer, and puts docxtpl placeholders in the
header lines. The question body goes where `{{p body }}` is (a sub-document built by render.py).

The header file has the school name, then the exam line, the subject, and three rows:
"Class: … Pages: 00" / "Date: … Max. Marks: 00" / "Roll No.: … Duration: 0 hrs.".
"""
from __future__ import annotations

import copy
import sys
from pathlib import Path

import docx
from docx.enum.text import WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

TEMPLATE = Path(__file__).parent / "templates" / "school_paper.docx"


def _text_width(document) -> int:
    s = document.sections[0]
    return s.page_width - s.left_margin - s.right_margin


def _reset(paragraph):
    """Remove the paragraph's runs, returning a copy of the first run's formatting."""
    runs = paragraph._p.findall(qn("w:r"))
    rpr = runs[0].find(qn("w:rPr")) if runs else None
    for el in list(paragraph._p):
        if el.tag != qn("w:pPr"):
            paragraph._p.remove(el)
    return copy.deepcopy(rpr) if rpr is not None else None


def _run(paragraph, rpr, text=None, tab=False):
    r = OxmlElement("w:r")
    if rpr is not None:
        r.append(copy.deepcopy(rpr))
    if tab:
        r.append(OxmlElement("w:tab"))
    if text is not None:
        t = OxmlElement("w:t")
        t.set(qn("xml:space"), "preserve")
        t.text = text
        r.append(t)
    paragraph._p.append(r)


def _numpages(paragraph, rpr):
    """A NUMPAGES field in the row's own (bold) font; Word fills in the count."""
    def run(child):
        r = OxmlElement("w:r")
        if rpr is not None:
            r.append(copy.deepcopy(rpr))
        r.append(child)
        paragraph._p.append(r)

    def fld_char(kind):
        el = OxmlElement("w:fldChar")
        el.set(qn("w:fldCharType"), kind)
        return el

    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " NUMPAGES \\* MERGEFORMAT "
    result = OxmlElement("w:t")
    result.text = "1"
    for child in (fld_char("begin"), instr, fld_char("separate"), result, fld_char("end")):
        run(child)


def _two_sided(paragraph, width, left, right, *, pages=False):
    """Rewrite a 'Label … Label' row as left text + right-aligned text on one tab stop."""
    rpr = _reset(paragraph)
    paragraph.paragraph_format.tab_stops.add_tab_stop(width, WD_TAB_ALIGNMENT.RIGHT)
    _run(paragraph, rpr, left)
    _run(paragraph, rpr, right, tab=True)
    if pages:
        _numpages(paragraph, rpr)


def build(source: Path, out: Path = TEMPLATE) -> Path:
    d = docx.Document(str(source))
    p = d.paragraphs
    texts = [x.text for x in p]
    if not (texts[0].strip() and "Class" in texts[3] and "Date" in texts[4] and "Roll" in texts[5]):
        raise SystemExit("This doesn't look like the school header file (lines 4-6 should be "
                         "Class / Date / Roll No.).")
    width = _text_width(d)

    rpr = _reset(p[1])
    _run(p[1], rpr, "{{ exam }}")
    rpr = _reset(p[2])
    _run(p[2], rpr, "{{ subject }}")
    _two_sided(p[3], width, "Class: {{ grade }}", "Pages: ", pages=True)
    _two_sided(p[4], width, "Date: {{ date }}", "Max. Marks: {{ max_marks }}")
    _two_sided(p[5], width, "Roll No.: ", "Duration: {{ duration }}")

    # Drop the empty lines after the header; the body goes in one placeholder paragraph.
    for extra in p[7:]:
        extra._p.getparent().remove(extra._p)
    body = p[6]
    _reset(body)
    body.add_run("{{p body }}")

    out.parent.mkdir(parents=True, exist_ok=True)
    d.save(str(out))
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    print("Template written to", build(Path(sys.argv[1])))
