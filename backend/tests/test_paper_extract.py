import io
import json

import pytest
from PIL import Image

from app.llm.router import LLMResult
from app.paper.extract import ExtractionError, extract_paper
from app.paper.images import ImageError, prepare

GOOD = json.dumps({
    "header": {"exam": "P-T 2", "subject": "Mathematics", "grade": "VII", "max_marks": 2},
    "sections": [{"title": "Section A", "instruction": "Choose the correct answer.",
                  "questions": [{"number": 1, "kind": "mcq", "text": "2 + 2 = ?",
                                 "options": ["3", "4", "5", "6"], "marks": 2}]}],
})


class StubLLM:
    """Stands in for LLMRouter: returns the queued replies in order."""

    def __init__(self, vision_reply, text_replies=()):
        self.vision_reply = vision_reply
        self.text_replies = list(text_replies)
        self.vision_calls = self.text_calls = 0

    def vision(self, prompt, images, *, json_mode=False, temperature=0.0):
        self.vision_calls += 1
        assert json_mode and images
        return LLMResult(text=self.vision_reply, provider="stub")

    def text(self, messages, *, json_mode=False, temperature=0.2):
        self.text_calls += 1
        return LLMResult(text=self.text_replies.pop(0), provider="stub")


def test_reads_fenced_json_and_tidies_the_header():
    llm = StubLLM(f"Here is the paper:\n```json\n{GOOD}\n```")
    paper = extract_paper([b"img"], llm=llm)
    q = paper.sections[0].questions[0]
    assert (q.number, q.options, q.marks) == ("1", ["3", "4", "5", "6"], 2)
    assert paper.header.exam == "PERIODIC TEST - II"
    assert (llm.vision_calls, llm.text_calls) == (1, 0)


def test_broken_json_is_repaired_once():
    llm = StubLLM('{"header": {}, "sections": [', text_replies=[GOOD])
    paper = extract_paper([b"img"], llm=llm)
    assert paper.sections[0].questions[0].text == "2 + 2 = ?"
    assert llm.text_calls == 1


def test_unreadable_reply_and_empty_paper_raise():
    with pytest.raises(ExtractionError):
        extract_paper([b"img"], llm=StubLLM("no json here", text_replies=["still none"]))
    with pytest.raises(ExtractionError, match="No questions"):
        extract_paper([b"img"], llm=StubLLM('{"sections": []}'))
    with pytest.raises(ExtractionError):
        extract_paper([], llm=StubLLM(GOOD))


def _jpeg(w, h, orientation=None) -> bytes:
    img = Image.new("RGB", (w, h), "white")
    out = io.BytesIO()
    exif = Image.Exif()
    if orientation:
        exif[0x0112] = orientation
    img.save(out, "JPEG", exif=exif)
    return out.getvalue()


def test_prepare_turns_upright_rotates_and_shrinks():
    size = lambda b: Image.open(io.BytesIO(b)).size  # noqa: E731
    assert size(prepare(_jpeg(400, 300, orientation=6))) == (300, 400)  # phone said "rotate 90°"
    assert size(prepare(_jpeg(400, 300), rotate=90)) == (300, 400)
    assert max(size(prepare(_jpeg(4000, 3000)))) == 2000
    with pytest.raises(ImageError):
        prepare(b"not an image")
