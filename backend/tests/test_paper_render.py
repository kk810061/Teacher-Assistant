import datetime as dt
import io
import json
from pathlib import Path

import docx

from app.paper.render import academic_year, exam_line, file_name, render_docx
from app.paper.schema import Paper

FIXTURE = Path(__file__).parent / "fixtures" / "paper.json"


def rendered() -> tuple[Paper, docx.document.Document, list[str]]:
    p = Paper.model_validate(json.loads(FIXTURE.read_text(encoding="utf-8")))
    d = docx.Document(io.BytesIO(render_docx(p)))
    return p, d, [x.text for x in d.paragraphs]


def test_header_is_filled_in_the_school_layout():
    _, d, lines = rendered()
    assert lines[0] == "ST. ALOYSIUS SENIOR SECONDARY SCHOOL, CANTT."
    assert lines[1].startswith("PERIODIC TEST - II (")
    assert lines[2] == "MATHEMATICS"
    assert lines[3].startswith("Class: VII\tPages: ")
    assert lines[4] == "Date: 15/12/2026\tMax. Marks: 19"
    assert lines[5] == "Roll No.: \tDuration: 1 hr."
    assert "NUMPAGES" in d.element.xml  # Word counts the pages itself
    assert "{{" not in d.element.xml and "{%" not in d.element.xml


def test_body_layout():
    _, _, lines = rendered()
    body = "\n".join(lines)
    assert "\tSECTION A" in lines and "\tSECTION C\t(2 × 5 = 10)" in lines
    assert "Choose the correct answer." in lines
    assert "1.\tWhat is 24 ÷ (−4) × 2?\t[1]" in lines
    # short options share one line; long ones go two per line
    assert "(a) +12\t(b) −12\t(c) +3\t(d) −3" in lines
    assert "(a) Two angles and the included side\t(b) Two sides and the included angle" in lines
    # sub-parts carry their own marks, the stem has none
    assert "5.\tFind the values of the following expressions." in lines
    assert "(a)\t(−7) × 4 × (−1)\t[1]" in lines
    assert "[Figure: paste the diagram from page 3 here]" in body
    assert "Reason (R)" in body


def test_max_marks_defaults_to_the_total():
    p = Paper.model_validate(json.loads(FIXTURE.read_text(encoding="utf-8")))
    p.header.max_marks = None
    lines = [x.text for x in docx.Document(io.BytesIO(render_docx(p))).paragraphs]
    assert lines[4].endswith("Max. Marks: 19")


def test_exam_line_and_file_name():
    assert academic_year(dt.date(2026, 12, 7)) == "2026-2027"
    assert academic_year(dt.date(2027, 2, 1)) == "2026-2027"
    assert academic_year(dt.date(2027, 4, 1)) == "2027-2028"
    assert exam_line("P-T 2").startswith("PERIODIC TEST - II (20")
    assert exam_line("PERIODIC TEST - I (2026-2027)") == "PERIODIC TEST - I (2026-2027)"
    p, _, _ = rendered()
    assert file_name(p) == "PERIODIC_TEST_-_II_Class_VII_Mathematics.docx"
