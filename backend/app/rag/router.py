"""HTTP endpoints for the syllabus chat."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool

from ..llm.base import AllProvidersFailed
from ..llm.router import get_llm
from .chat import ChatRequest, ChatResponse, SyllabusChat
from .embeddings import get_embedder
from .store import get_store

router = APIRouter(prefix="/rag", tags=["syllabus"])


def get_chat() -> SyllabusChat:
    return SyllabusChat(get_llm(), get_store(), get_embedder())


@router.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest) -> ChatResponse:
    if get_store().count() == 0:
        raise HTTPException(503, "No syllabus has been ingested yet. Run: python -m app.rag.ingest")
    try:
        return await run_in_threadpool(get_chat().respond, req)
    except AllProvidersFailed as exc:
        raise HTTPException(503, f"All LLM providers are busy or failing. Try again shortly. ({exc})")


@router.get("/catalog")
async def catalog() -> list[dict]:
    """Classes and their chapters (key, number, part, title, sections) for filters."""
    return await run_in_threadpool(get_store().catalog)


@router.get("/stats")
async def stats() -> dict:
    return {"chunks": get_store().count()}
