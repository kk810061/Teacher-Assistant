"""Teacher assistant over the textbooks: condense -> retrieve -> answer or write questions, with citations."""
from __future__ import annotations

import logging
import re
from typing import Literal

from pydantic import BaseModel, Field

from ..config import get_settings
from ..llm.base import Message
from ..llm.router import LLMRouter
from .store import Hit
from .topic_terms import build_vocab, names_maths_term

log = logging.getLogger(__name__)

NOT_FOUND = (
    "I couldn't find this in the textbooks. Mention the topic (e.g. \"fractions\"), "
    "or pick a chapter in the sidebar so I know which part of the book to use."
)
HISTORY_TURNS = 6
CHAPTER_POOL = 30  # chunks fetched when a whole chapter is in scope, before picking a spread
CHAPTER_K = 8  # chunks given to the model when a chapter is in scope


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    history: list[ChatTurn] = []
    grade: str | None = Field(default=None, description='Class, e.g. "7"')
    chapter: str | None = Field(default=None, description='Chapter key from /rag/catalog, e.g. "2.3"')


class Citation(BaseModel):
    n: int
    label: str  # "Class 7 Part 2 · Ch 3 Finding Common Ground · 3.1 The Greatest of All · p.50"
    source_file: str
    book: str
    grade: str
    chapter: str
    chapter_title: str
    section: str
    page_start: int
    page_end: int
    pdf_page_start: int
    pdf_page_end: int
    appendix: bool
    similarity: float
    text: str


class ChatResponse(BaseModel):
    answer: str
    citations: list[Citation]
    provider: str | None = None
    standalone_query: str
    grounded: bool


SYSTEM_PROMPT = """You are an assistant for school mathematics TEACHERS. You work only from the \
numbered textbook excerpts provided. Work out from the teacher's message what they need:

1. A doubt or explanation (a concept, a method, an exercise, "why does..."):
   - Answer accurately and step by step, at the level of the class the excerpt comes from.
   - If the teacher gives their own numbers or example, work it out using the method in the excerpts.
   - Excerpts labelled "Solutions" are the textbook's answer key; use them for answers to exercises.

2. Questions (practice, homework, test, MCQ, short/long answer, case-study, worksheet, etc.):
   - Write NEW questions grounded in the excerpts, matching the textbook's level and style.
     Change numbers and contexts; don't copy textbook questions word for word unless asked.
   - Follow the requested count, type, difficulty and marks. If not given: 5 questions,
     mixed difficulty, each labelled (Easy / Medium / Hard) with suggested marks.
   - Case-study questions: a short real-life passage or situation, then 3-4 sub-questions about it.
   - MCQs: four options (a)-(d), one correct.
   - Do NOT include answers, solutions or an answer key unless the teacher's message asks for
     them (e.g. "with answers", "answer key", "solutions"). End instead with one short question
     asking whether they want the answer key. Write only that question: no label or prefix
     before it, and no horizontal rule.

Rules for both:
- Use only the excerpts. If they don't cover the request, say so plainly; don't use outside knowledge.
- Cite the excerpt you used in square brackets, e.g. [1] or [2][3] (for questions, at the end of each).
- Be concise. Use headings, numbered lists and plain-text maths (e.g. 2 × 3, 3/4, x²)."""

CONDENSE_SYSTEM = """Rewrite the teacher's latest message as a standalone search query for a maths \
textbook, resolving pronouns and references using the conversation. Keep the maths topic; drop \
instructions about format or count. Output only the rewritten query."""


def hit_label(h: Hit) -> str:
    parts = [h.book, f"Ch {h.chapter_no} {h.chapter_title}".strip()]
    if h.section and not h.appendix:
        parts.append(h.section)
    parts.append(h.page_label)
    return " · ".join(p for p in parts if p)


def spread_across_sections(hits: list[Hit], k: int) -> list[Hit]:
    """Pick k hits covering as many sections as possible (best hit per section first), so
    chapter-wide requests ("questions from this chapter") see the whole chapter."""
    chosen: list[Hit] = []
    seen: set[str] = set()
    for h in hits:  # hits arrive best-first
        key = h.section or h.id
        if key not in seen:
            seen.add(key)
            chosen.append(h)
            if len(chosen) == k:
                return chosen
    for h in hits:
        if len(chosen) == k:
            break
        if h not in chosen:
            chosen.append(h)
    return chosen


def scope_label(hits: list[Hit], req: "ChatRequest") -> str:
    if req.chapter and hits:
        h = hits[0]
        return f"{h.book}, Chapter {h.chapter_no}: {h.chapter_title}"
    if req.grade:
        return f"Class {req.grade} (all chapters)"
    return "All classes"


def format_context(hits: list[Hit]) -> str:
    return "\n\n---\n\n".join(f"[{i}] ({hit_label(h)})\n{h.text}" for i, h in enumerate(hits, 1))


_CITE = re.compile(r"\[(\d+(?:\s*[,;]\s*\d+)*)\]")


def cited_numbers(text: str, max_n: int) -> list[int]:
    found: list[int] = []
    for m in _CITE.finditer(text):
        for part in re.split(r"[,;]", m.group(1)):
            n = int(part.strip())
            if 1 <= n <= max_n and n not in found:
                found.append(n)
    return sorted(found)


class SyllabusChat:
    def __init__(self, llm: LLMRouter, store, embedder, *, top_k: int | None = None,
                 min_similarity: float | None = None):
        s = get_settings()
        self.llm = llm
        self.store = store
        self.embedder = embedder
        self.top_k = top_k or s.rag_top_k
        self.min_similarity = s.rag_min_similarity if min_similarity is None else min_similarity
        self.term_min_similarity = min(s.rag_term_min_similarity, self.min_similarity)
        self._vocab: set[str] | None = None

    @property
    def vocab(self) -> set[str]:
        """Maths words (built once from the book catalogue) for the short-question check."""
        if self._vocab is None:
            catalog = self.store.catalog() if hasattr(self.store, "catalog") else []
            self._vocab = build_vocab(catalog)
        return self._vocab

    def condense(self, req: ChatRequest) -> str:
        if not req.history:
            return req.message
        convo = "\n".join(f"{t.role}: {t.content}" for t in req.history[-HISTORY_TURNS:])
        try:
            res = self.llm.text(
                [
                    Message("system", CONDENSE_SYSTEM),
                    Message("user", f"Conversation:\n{convo}\n\nLatest message: {req.message}"),
                ],
                temperature=0.0,
            )
            q = res.text.strip().strip('"')
            return q if 0 < len(q) < 500 else req.message
        except Exception as exc:  # noqa: BLE001 - fall back to raw message
            log.warning("query condensing failed, using raw message: %s", exc)
            return req.message

    def retrieve(self, query: str, grade: str | None = None, chapter: str | None = None) -> list[Hit]:
        emb = self.embedder.embed_query(query)
        if chapter:
            # The teacher already chose the chapter, so no relevance cut-off: requests like
            # "case-study questions from this chapter" name no topic. Spread across sections.
            pool = self.store.query(emb, CHAPTER_POOL, grade=grade or None, chapter=chapter)
            return spread_across_sections(pool, max(self.top_k, CHAPTER_K))
        hits = self.store.query(emb, self.top_k, grade=grade or None)
        # Short questions embed weakly, so one that names a maths term gets a lower bar.
        cutoff = (self.term_min_similarity if names_maths_term(query, self.vocab)
                  else self.min_similarity)
        return [h for h in hits if h.similarity >= cutoff]

    def respond(self, req: ChatRequest) -> ChatResponse:
        query = self.condense(req)
        hits = self.retrieve(query, req.grade, req.chapter)
        if not hits:
            return ChatResponse(answer=NOT_FOUND, citations=[], standalone_query=query, grounded=False)

        user = (f"Selected scope: {scope_label(hits, req)}\n\n"
                f"Textbook excerpts:\n\n{format_context(hits)}\n\n"
                f"Teacher's message: {req.message}")
        history = [Message(t.role, t.content) for t in req.history[-HISTORY_TURNS:]]
        res = self.llm.text([Message("system", SYSTEM_PROMPT), *history, Message("user", user)])
        nums = cited_numbers(res.text, len(hits)) or list(range(1, len(hits) + 1))
        fields = ("source_file", "book", "grade", "chapter", "chapter_title", "section", "page_start",
                  "page_end", "pdf_page_start", "pdf_page_end", "appendix", "similarity", "text")
        citations = [
            Citation(n=n, label=hit_label(hits[n - 1]), **{k: getattr(hits[n - 1], k) for k in fields})
            for n in nums
        ]
        return ChatResponse(
            answer=res.text.strip(),
            citations=citations,
            provider=res.provider,
            standalone_query=query,
            grounded=True,
        )
