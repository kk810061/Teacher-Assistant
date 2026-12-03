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
    "I couldn't find this in the syllabus material. Try rephrasing, "
    "or remove the unit filter if one is set."
)
HISTORY_TURNS = 6


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    history: list[ChatTurn] = []
    unit: str | None = None
    mode: Literal["answer", "suggest"] = "answer"
    num_questions: int = Field(default=5, ge=1, le=15)
    difficulty: Literal["easy", "medium", "hard", "mixed"] = "mixed"


class Citation(BaseModel):
    n: int
    source_file: str
    unit: str
    topic: str
    page_start: int
    page_end: int
    similarity: float
    text: str


class ChatResponse(BaseModel):
    answer: str
    citations: list[Citation]
    provider: str | None = None
    standalone_query: str
    grounded: bool


ANSWER_SYSTEM = """You are a study assistant for a university course. Answer ONLY using the numbered \
syllabus excerpts provided. Rules:
- Cite every claim with the excerpt number in square brackets, e.g. [1] or [2][3].
- If the excerpts do not contain the answer, say so plainly. Do not use outside knowledge.
- Be concise and student-friendly. Use short paragraphs or bullet points."""

SUGGEST_SYSTEM = """You write practice and assignment questions for a university course, using ONLY \
the numbered syllabus excerpts provided. Match the style and level of the material. Rules:
- Every question must be answerable from the excerpts; cite the excerpt it comes from, e.g. [2].
- Label each question with a difficulty (Easy / Medium / Hard) and suggested marks.
- Vary the question types (define, explain, compare, apply, numerical where the material allows).
- Number the questions. Do not include answers."""

CONDENSE_SYSTEM = """Rewrite the user's latest message as a standalone search query for a syllabus, \
resolving pronouns and references using the conversation. Output only the rewritten query."""


def format_context(hits: list[Hit]) -> str:
    blocks = []
    for i, h in enumerate(hits, 1):
        pages = f"p.{h.page_start}" if h.page_start == h.page_end else f"pp.{h.page_start}-{h.page_end}"
        label = ", ".join(x for x in [f"Unit {h.unit}" if h.unit else "", h.topic, pages] if x)
        blocks.append(f"[{i}] ({label})\n{h.text}")
    return "\n\n---\n\n".join(blocks)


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

    def retrieve(self, query: str, unit: str | None) -> list[Hit]:
        hits = self.store.query(self.embedder.embed_query(query), self.top_k, unit=unit or None)
        return [h for h in hits if h.similarity >= self.min_similarity]

    def respond(self, req: ChatRequest) -> ChatResponse:
        query = self.condense(req)
        hits = self.retrieve(query, req.unit)
        if not hits:
            return ChatResponse(answer=NOT_FOUND, citations=[], standalone_query=query, grounded=False)

        context = format_context(hits)
        if req.mode == "suggest":
            system = SUGGEST_SYSTEM
            diff = "a mix of difficulties" if req.difficulty == "mixed" else f"{req.difficulty} difficulty"
            user = (f"Syllabus excerpts:\n\n{context}\n\n"
                    f"Write {req.num_questions} questions at {diff} on: {req.message}")
            history: list[Message] = []
        else:
            system = ANSWER_SYSTEM
            user = f"Syllabus excerpts:\n\n{context}\n\nQuestion: {req.message}"
            history = [Message(t.role, t.content) for t in req.history[-HISTORY_TURNS:]]

        res = self.llm.text([Message("system", system), *history, Message("user", user)])
        nums = cited_numbers(res.text, len(hits)) or list(range(1, len(hits) + 1))
        citations = [
            Citation(n=n, **{k: getattr(hits[n - 1], k) for k in
                             ("source_file", "unit", "topic", "page_start", "page_end", "similarity", "text")})
            for n in nums
        ]
        return ChatResponse(
            answer=res.text.strip(),
            citations=citations,
            provider=res.provider,
            standalone_query=query,
            grounded=True,
        )
