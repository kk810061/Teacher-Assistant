"""Grounded chat over the syllabus: condense -> retrieve -> answer with citations."""
from __future__ import annotations

import logging
import re
from typing import Literal

from pydantic import BaseModel, Field

from ..config import get_settings
from ..llm.base import Message
from ..llm.router import LLMRouter
from .store import Hit

log = logging.getLogger(__name__)

NOT_FOUND = (
    "I couldn't find this in the textbooks. Try rephrasing, "
    "or widen the class/chapter filter if one is set."
)
HISTORY_TURNS = 6


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    history: list[ChatTurn] = []
    grade: str | None = Field(default=None, description='Class, e.g. "7"')
    chapter: str | None = Field(default=None, description='Chapter key from /rag/catalog, e.g. "2.3"')
    mode: Literal["answer", "suggest"] = "answer"
    num_questions: int = Field(default=5, ge=1, le=15)
    difficulty: Literal["easy", "medium", "hard", "mixed"] = "mixed"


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


ANSWER_SYSTEM = """You are a friendly study assistant for school mathematics. Answer ONLY using the \
numbered textbook excerpts provided. Rules:
- Cite every claim with the excerpt number in square brackets, e.g. [1] or [2][3].
- If the excerpts do not contain the answer, say so plainly. Do not use outside knowledge.
- When the student gives their own numbers or example, DO work it out: apply the method from the \
excerpts to their numbers step by step, and cite the excerpt the method comes from.
- Explain at the level of the class the excerpt comes from. Show working step by step for problems.
- Excerpts labelled "Solutions" are the textbook's answer key; prefer them for answers to exercises.
- Be concise. Use short paragraphs, bullet points, and plain-text maths (e.g. 2 × 3, 3/4, x²)."""

SUGGEST_SYSTEM = """You write practice questions for school mathematics, using ONLY the numbered \
textbook excerpts provided. Match the style, wording and level of the textbook. Rules:
- Every question must be answerable from the excerpts; cite the excerpt it comes from, e.g. [2].
- Label each question with a difficulty (Easy / Medium / Hard) and suggested marks.
- Vary the question types (recall, explain, compute, reason, word problems) where the material allows.
- Do not copy textbook questions word for word; change numbers or context.
- Number the questions. Do not include answers."""

CONDENSE_SYSTEM = """Rewrite the user's latest message as a standalone search query for a maths \
textbook, resolving pronouns and references using the conversation. Output only the rewritten query."""


def hit_label(h: Hit) -> str:
    parts = [h.book, f"Ch {h.chapter_no} {h.chapter_title}".strip()]
    if h.section and not h.appendix:
        parts.append(h.section)
    parts.append(h.page_label)
    return " · ".join(p for p in parts if p)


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
        hits = self.store.query(self.embedder.embed_query(query), self.top_k,
                                grade=grade or None, chapter=chapter or None)
        return [h for h in hits if h.similarity >= self.min_similarity]

    def respond(self, req: ChatRequest) -> ChatResponse:
        query = self.condense(req)
        hits = self.retrieve(query, req.grade, req.chapter)
        if not hits:
            return ChatResponse(answer=NOT_FOUND, citations=[], standalone_query=query, grounded=False)

        context = format_context(hits)
        if req.mode == "suggest":
            system = SUGGEST_SYSTEM
            diff = "a mix of difficulties" if req.difficulty == "mixed" else f"{req.difficulty} difficulty"
            user = (f"Textbook excerpts:\n\n{context}\n\n"
                    f"Write {req.num_questions} questions at {diff} on: {req.message}")
            history: list[Message] = []
        else:
            system = ANSWER_SYSTEM
            user = f"Textbook excerpts:\n\n{context}\n\nQuestion: {req.message}"
            history = [Message(t.role, t.content) for t in req.history[-HISTORY_TURNS:]]

        res = self.llm.text([Message("system", system), *history, Message("user", user)])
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
