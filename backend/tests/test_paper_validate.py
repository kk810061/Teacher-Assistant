import json
from pathlib import Path

from app.paper.schema import Paper, Question, Section, normalise_exam
from app.paper.validate import check, has_errors

FIXTURE = Path(__file__).parent / "fixtures" / "paper.json"


def paper() -> Paper:
    return Paper.model_validate(json.loads(FIXTURE.read_text(encoding="utf-8")))


def messages(p: Paper, level: str) -> list[str]:
    return [f"{i.where}: {i.message}" for i in check(p) if i.level == level]


def test_fixture_has_no_errors():
    p = paper()
    assert p.total_marks() == 19
    assert not has_errors(check(p))


def test_marks_total_must_match_max_marks():
    p = paper()
    p.header.max_marks = 20
    assert any("add up to 19 marks but Max. Marks is 20" in m for m in messages(p, "error"))


def test_missing_marks_is_an_error_but_parts_marks_count():
    p = paper()
    p.sections[0].questions[0].marks = None
    errors = messages(p, "error")
    assert "Q 1: Marks are missing." in errors
    # Q5 has no marks of its own, only its parts: that's fine.
    assert not any(e.startswith("Q 5:") for e in errors)


def test_duplicate_and_skipped_numbers():
    p = paper()
    p.sections[0].questions[1].number = "1"
    assert any("Question number 1 is used 2 times" in m for m in messages(p, "error"))
    p = paper()
    p.sections[2].questions[1].number = "10"
    assert any("skip 8, 9" in m for m in messages(p, "warning"))


def test_section_marks_note_is_checked():
    p = paper()
    p.sections[2].marks_note = "3 × 5 = 15"
    warnings = messages(p, "warning")
    assert any("says 3 questions but the section has 2" in m for m in warnings)
    assert any("add up to 10 but the marks note says 15" in m for m in warnings)


def test_mcq_option_count_unclear_words_and_figures():
    p = paper()
    q = p.sections[0].questions[0]
    q.options = q.options[:3]
    q.unclear = ["÷"]
    warnings = messages(p, "warning")
    assert any("has 3 options instead of 4" in m for m in warnings)
    assert any("couldn't be read (best guess: ÷)" in m for m in warnings)
    assert any(m.startswith("Q 6:") and "figure on page 3" in m for m in warnings)


def test_empty_paper_is_an_error():
    assert has_errors(check(Paper(sections=[Section(title="Section A")])))


def test_question_number_and_kind_are_normalised():
    q = Question.model_validate({"number": 7, "kind": "fill in the blanks"})
    assert (q.number, q.kind) == ("7", "other")
    assert Question.model_validate({"number": "3."}).number == "3"


def test_exam_shorthand():
    assert normalise_exam("P-T 2") == "PERIODIC TEST - II"
    assert normalise_exam("pt-1") == "PERIODIC TEST - I"
    assert normalise_exam("Periodic Test III") == "PERIODIC TEST - III"
    assert normalise_exam("Half yearly examination") == "HALF YEARLY EXAMINATION"
    assert normalise_exam(None) is None
