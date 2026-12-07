"""FastAPI entry point.

Run from the backend/ folder:  uvicorn app.main:app --reload
"""
from __future__ import annotations

import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .llm.router import get_llm
from .paper.router import router as paper_router
from .rag.router import router as rag_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def _warm_up() -> None:
    # Loading the embedding model takes a few seconds; do it off the request path.
    from .rag.embeddings import get_embedder
    from .rag.store import get_store

    get_store()
    get_embedder().embed_query("warm up")


@asynccontextmanager
async def lifespan(app: FastAPI):
    threading.Thread(target=_warm_up, daemon=True).start()
    yield


app = FastAPI(title="Exam & Syllabus Assistant", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8501", "http://127.0.0.1:8501"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(rag_router)
app.include_router(paper_router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "providers": get_llm().status()}
