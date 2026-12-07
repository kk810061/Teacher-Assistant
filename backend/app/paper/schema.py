"""The structured question paper: what the vision model returns, the review screen edits and
the Word renderer reads."""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Kind = Literal["mcq", "assertion_reason", "short", "long", "other"]

_ROMAN = {"1": "I", "2": "II", "3": "III", "4": "IV"}
_PT = re.compile(r"^\s*(?:P\.?\s*[-–]?\s*T\.?|PERIODIC\s+TEST)\s*[-–:]?\s*(\d|IV|I{1,3})\s*$", re.IGNORECASE)


def normalise_exam(exam: str | None) -> str | None:
    """Teachers' shorthand -> the school's wording: "P-T 2" / "PT-2" -> "PERIODIC TEST - II"."""
    if not exam:
        return exam
    m = _PT.match(exam)
    if m:
        n = m[1].upper()
        return f"PERIODIC TEST - {_ROMAN.get(n, n)}"
    return exam.strip().upper()


class Header(BaseModel):
    exam: str | None = None        # e.g. "PERIODIC TEST - II (2026-2027)"
    subject: str | None = None     # e.g. "Mathematics"
    grade: str | None = None       # e.g. "VII" or "7"
    date: str | None = None
    max_marks: float | None = None
    duration: str | None = None    # e.g. "1.5 hrs."


class Part(BaseModel):
    label: str = ""                # "a", "b", ...
    text: str = ""
    marks: float | None = None


class Question(BaseModel):
    number: str = ""
    kind: Kind = "short"
    text: str = ""
    options: list[str] = Field(default_factory=list)
    parts: list[Part] = Field(default_factory=list)
    marks: float | None = None
    has_figure: bool = False
    figure_page: int | None = None  # 1-based photo the figure is on
    unclear: list[str] = Field(default_factory=list)

    @field_validator("number", mode="before")
    @classmethod
    def _number_as_text(cls, v):
        return "" if v is None else str(v).strip().rstrip(".")

    @field_validator("kind", mode="before")
    @classmethod
    def _known_kind(cls, v):
        return v if v in ("mcq", "assertion_reason", "short", "long", "other") else "other"

    def total_marks(self) -> float | None:
        """The question's marks, or the sum of its parts' marks when only those are given."""
        if self.marks is not None:
            return self.marks
        if self.parts and all(p.marks is not None for p in self.parts):
            return sum(p.marks for p in self.parts)
        return None


class Section(BaseModel):
    title: str = ""                # "Section A"
    instruction: str = ""          # "Choose the correct answer."
    marks_note: str = ""           # "5 × 3 = 15"
    questions: list[Question] = Field(default_factory=list)


class Paper(BaseModel):
    header: Header = Field(default_factory=Header)
    sections: list[Section] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)  # anything else the reader wants to tell the teacher

    def questions(self):
        for s in self.sections:
            yield from s.questions

    def total_marks(self) -> float | None:
        marks = [q.total_marks() for q in self.questions()]
        return None if not marks or any(m is None for m in marks) else sum(marks)
