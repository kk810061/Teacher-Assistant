from app.llm.base import Message
from app.llm.router import LLMResult
from app.rag.chat import (
    NOT_FOUND,
    ChatRequest,
    SyllabusChat,
    cited_numbers,
    hit_label,
    spread_across_sections,
)
from app.rag.store import Hit, build_where


class FakeLLM:
    def __init__(self, reply="A ray starts at a point and goes on forever [2]."):
        self.reply = reply
        self.calls: list[list[Message]] = []

    def text(self, messages, **kw):
        self.calls.append(messages)
        if messages[0].content.startswith("Rewrite"):
            return LLMResult("what is a line segment", "fake")
        return LLMResult(self.reply, "fake")


class FakeStore:
    def __init__(self, hits):
        self.hits = hits
        self.last_filters = None

    def query(self, emb, k, grade=None, chapter=None):
        self.last_filters = (grade, chapter)
        return [h for h in self.hits if (grade is None or h.grade == grade)
                and (chapter is None or h.chapter == chapter)][:k]


class FakeEmbedder:
    def embed_query(self, text):
        return [0.0]


def hit(n, grade="6", chapter="2", sim=0.8, appendix=False, section="2.4 Ray"):
    return Hit(id=f"s::{n}", text=f"chunk {n}", source_file="Class 6/fegp102.pdf", book=f"Class {grade}",
               grade=grade, chapter=chapter, chapter_no=int(chapter.split(".")[-1]),
               chapter_title="Lines and Angles", section="" if appendix else section,
               page_start=0 if appendix else 14 + n, page_end=0 if appendix else 14 + n,
               pdf_page_start=n, pdf_page_end=n, appendix=appendix, similarity=sim)


def make(hits, llm=None, min_sim=0.45):
    return SyllabusChat(llm or FakeLLM(), FakeStore(hits), FakeEmbedder(), top_k=5, min_similarity=min_sim)


def test_cited_numbers():
    assert cited_numbers("a [1] b [3, 2] c [9] [1]", 3) == [1, 2, 3]
    assert cited_numbers("nothing", 3) == []


def test_labels():
    assert hit_label(hit(1)) == "Class 6 · Ch 2 Lines and Angles · 2.4 Ray · p.15"
    sol = hit(43, appendix=True)
    sol.section = "Solutions"
    assert hit_label(sol) == "Class 6 · Ch 2 Lines and Angles · Solutions, PDF p.43"


def test_build_where():
    assert build_where() is None
    assert build_where("6") == {"grade": "6"}
    assert build_where("7", "2.3") == {"$and": [{"grade": "7"}, {"chapter": "2.3"}]}


def test_answer_with_citation_mapping():
    res = make([hit(1), hit(2), hit(3)]).respond(ChatRequest(message="What is a ray?"))
    assert res.grounded and res.provider == "fake"
    assert [c.n for c in res.citations] == [2]
    assert res.citations[0].page_start == 16 and res.citations[0].label.endswith("p.16")


def test_not_found_skips_llm():
    llm = FakeLLM()
    res = make([hit(1, sim=0.2)], llm=llm).respond(ChatRequest(message="Who won the world cup?"))
    assert res.answer == NOT_FOUND and not res.grounded and llm.calls == []


def test_history_condense_and_class_chapter_filter():
    chat = make([hit(1), hit(2, grade="7", chapter="2.3")])
    req = ChatRequest(message="and a segment?", grade="7", chapter="2.3",
                      history=[{"role": "user", "content": "what is a ray"},
                               {"role": "assistant", "content": "A ray ..."}])
    res = chat.respond(req)
    assert res.standalone_query == "what is a line segment"
    assert chat.store.last_filters == ("7", "2.3")
    assert all(c.grade == "7" for c in res.citations)


def test_question_request_prompt_includes_scope():
    llm = FakeLLM("1. Draw a ray. (Easy, 2 marks) [1]")
    make([hit(1)], llm=llm).respond(ChatRequest(message="Write 3 case-study questions", grade="6",
                                                chapter="2"))
    system, user = llm.calls[-1][0].content, llm.calls[-1][-1].content
    assert "TEACHERS" in system and "Case-study questions" in system
    assert "Selected scope: Class 6, Chapter 2: Lines and Angles" in user
    assert user.endswith("Teacher's message: Write 3 case-study questions")


def test_chapter_scope_ignores_similarity_cutoff():
    # "questions from this chapter" names no topic, so similarity is low; the chapter was chosen.
    low = [hit(i, sim=0.3) for i in range(1, 4)]
    res = make(low).respond(ChatRequest(message="Give case study questions from this chapter",
                                        grade="6", chapter="2"))
    assert res.grounded and res.citations
    # ...but without a chapter the cut-off still refuses it
    assert not make(low).respond(ChatRequest(message="Give case study questions", grade="6")).grounded


def test_spread_across_sections():
    hits = [hit(1, section="2.1"), hit(2, section="2.1"), hit(3, section="2.2"), hit(4, section="2.1"),
            hit(5, section="2.3")]
    assert [h.id for h in spread_across_sections(hits, 3)] == ["s::1", "s::3", "s::5"]
    assert [h.id for h in spread_across_sections(hits, 4)] == ["s::1", "s::3", "s::5", "s::2"]


def test_short_maths_question_gets_lower_cutoff():
    # "What is a ray?" embeds weakly (~0.6) but names a maths term, so it is answered...
    ray = make([hit(1, sim=0.6)], min_sim=0.7).respond(ChatRequest(message="What is a ray?"))
    assert ray.grounded
    # ...while an off-topic question at the same score is still refused.
    off = make([hit(1, sim=0.6)], min_sim=0.7).respond(ChatRequest(message="Explain the water cycle"))
    assert not off.grounded and off.answer == NOT_FOUND
    # Below the lower bar even a maths term is refused.
    assert not make([hit(1, sim=0.5)], min_sim=0.7).respond(ChatRequest(message="What is a ray?")).grounded
