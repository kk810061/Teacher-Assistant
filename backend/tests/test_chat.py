from app.llm.base import Message
from app.llm.router import LLMResult
from app.rag.chat import NOT_FOUND, ChatRequest, SyllabusChat, cited_numbers
from app.rag.store import Hit


class FakeLLM:
    def __init__(self, reply="Normalization reduces redundancy [2]."):
        self.reply = reply
        self.calls: list[list[Message]] = []

    def text(self, messages, **kw):
        self.calls.append(messages)
        if messages[0].content.startswith("Rewrite"):
            return LLMResult("what is third normal form", "fake")
        return LLMResult(self.reply, "fake")


class FakeStore:
    def __init__(self, hits):
        self.hits = hits
        self.last_unit = "unset"

    def query(self, emb, k, unit=None):
        self.last_unit = unit
        return [h for h in self.hits if unit is None or h.unit == unit][:k]


class FakeEmbedder:
    def embed_query(self, text):
        return [0.0]


def hit(n, unit="3", sim=0.8):
    return Hit(id=f"s::{n}", text=f"chunk {n}", source_file="s.pdf", unit=unit, topic="Normal forms",
               page_start=10 + n, page_end=10 + n, similarity=sim)


def make(hits, llm=None, min_sim=0.35):
    return SyllabusChat(llm or FakeLLM(), FakeStore(hits), FakeEmbedder(), top_k=5, min_similarity=min_sim)


def test_cited_numbers():
    assert cited_numbers("a [1] b [3, 2] c [9] [1]", 3) == [1, 2, 3]
    assert cited_numbers("nothing", 3) == []


def test_answer_with_citation_mapping():
    res = make([hit(1), hit(2), hit(3)]).respond(ChatRequest(message="What is normalization?"))
    assert res.grounded and res.provider == "fake"
    assert [c.n for c in res.citations] == [2]
    assert res.citations[0].page_start == 12


def test_not_found_skips_llm():
    llm = FakeLLM()
    res = make([hit(1, sim=0.1)], llm=llm).respond(ChatRequest(message="Who won the world cup?"))
    assert res.answer == NOT_FOUND and not res.grounded and llm.calls == []


def test_history_triggers_condense_and_unit_filter():
    chat = make([hit(1), hit(2, unit="4")])
    req = ChatRequest(message="and the third one?", unit="3",
                      history=[{"role": "user", "content": "explain 2NF"},
                               {"role": "assistant", "content": "2NF is ..."}])
    res = chat.respond(req)
    assert res.standalone_query == "what is third normal form"
    assert chat.store.last_unit == "3"


def test_suggest_mode_prompt():
    llm = FakeLLM("1. Define 3NF. (Easy, 2 marks) [1]")
    make([hit(1)], llm=llm).respond(ChatRequest(message="normal forms", mode="suggest", num_questions=3,
                                                difficulty="hard"))
    system, user = llm.calls[-1][0].content, llm.calls[-1][-1].content
    assert "practice and assignment questions" in system
    assert "Write 3 questions at hard difficulty on: normal forms" in user
