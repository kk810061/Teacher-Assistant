"""Read photos of question pages into a Paper with one vision-model call."""
from __future__ import annotations

import logging

from ..llm.base import Message
from ..llm.json_utils import parse_model
from ..llm.router import LLMRouter, get_llm
from .schema import Paper, normalise_exam

log = logging.getLogger(__name__)

PROMPT = """These photos are the pages, in order, of ONE school question paper written by a \
teacher (often handwritten on lined notebook paper). Transcribe it into JSON so it can be typeset.

Rules:
- Read every page in order as one paper. A question or its options may continue on the next page:
  join them into one question.
- IGNORE anything struck out or scribbled over (crossed-out words, questions or headings). If a
  heading or question was crossed out and written again, keep only the final version.
- Copy the teacher's wording exactly. Fix only obvious spelling slips. Never add questions, never
  answer them, never add options that aren't written.
- Write maths in plain Unicode: × ÷ − + = ≅ ∠ △ ° ² ³ √ π ≠ ≤ ≥, fractions as a/b, negative numbers
  as (−3). Use ∠ for angle and △ for triangle where the teacher wrote them.
- MCQs: put the question in "text" and each option, without its "(a)" label, in "options".
- Assertion-Reason: kind "assertion_reason"; text = "Assertion (A): ...\\nReason (R): ...". Add the
  usual A-R options only if the teacher wrote them.
- Sub-parts (a), (b) ... go in "parts" with label "a", "b" ...; the question "text" holds the
  common stem (it may be empty).
- If a question has a drawing (figure, diagram, triangle, circle, graph), set "has_figure": true and
  "figure_page" to the photo number (1-based) it is on. Do not describe the drawing in the text.
- A word you cannot read: write "[?]" in its place and list your best guess in "unclear".
- Marks: fill "marks" only where the teacher wrote them for that question or part. A section-level
  note such as "(5×3=15 M)" goes in that section's "marks_note" as "5 × 3 = 15"; you MAY then give
  each question of that section its share (3). Otherwise leave marks null; don't guess.
- Header: from the top of the first page. "MM"/"M.M." means max_marks. "P-T 2"/"PT-2" means
  exam "PERIODIC TEST - II". Class "7" -> grade "VII" (Roman numerals). Leave unknown fields null.
- Section titles like "Sec-A" -> "Section A". Keep each section's general instruction (e.g. "Choose
  the correct answer.") in "instruction", without its Roman numeral.
- "kind": "mcq", "assertion_reason", "short" (one-line answer, calculations), "long" (proofs,
  explanations, word problems) or "other".
- "notes": short messages to the teacher about anything you were unsure of (e.g. a duplicated
  question number). Empty list if none.

Return ONLY this JSON:
{"header": {"exam": str|null, "subject": str|null, "grade": str|null, "date": str|null,
            "max_marks": number|null, "duration": str|null},
 "sections": [{"title": str, "instruction": str, "marks_note": str,
               "questions": [{"number": str, "kind": str, "text": str, "options": [str],
                              "parts": [{"label": str, "text": str, "marks": number|null}],
                              "marks": number|null, "has_figure": bool, "figure_page": int|null,
                              "unclear": [str]}]}],
 "notes": [str]}"""

REPAIR_SYSTEM = """You fix JSON. Given text that should be a question-paper JSON object and the \
validation error, return only the corrected JSON object with the same content."""


class ExtractionError(RuntimeError):
    pass


def extract_paper(images: list[bytes], llm: LLMRouter | None = None) -> Paper:
    if not images:
        raise ExtractionError("Add at least one photo.")
    llm = llm or get_llm()
    reply = llm.vision(PROMPT, images, json_mode=True).text

    def repair(bad: str, error: str) -> str:
        log.warning("paper JSON invalid (%s); asking for a repair", error[:200])
        msgs = [Message("system", REPAIR_SYSTEM),
                Message("user", f"Error:\n{error[:2000]}\n\nText:\n{bad}")]
        return llm.text(msgs, json_mode=True, temperature=0.0).text

    try:
        paper = parse_model(reply, Paper, repair=repair)
    except ValueError as exc:  # JSONExtractionError and pydantic ValidationError are ValueErrors
        raise ExtractionError("The pages couldn't be read into a paper. Try clearer photos.") from exc
    if not any(s.questions for s in paper.sections):
        raise ExtractionError("No questions were found in these photos.")
    paper.header.exam = normalise_exam(paper.header.exam)
    return paper
