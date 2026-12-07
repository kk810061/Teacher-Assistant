"""Calls into the backend, in one of two modes.

- In-process (default, used on Streamlit Community Cloud): the chat code from backend/app
  runs inside the Streamlit process. No separate server is needed.
- HTTP: set BACKEND_URL (e.g. http://127.0.0.1:8000) to talk to a running FastAPI server.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

BACKEND_URL = os.environ.get("BACKEND_URL", "").strip().rstrip("/")
BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"


class BackendError(Exception):
    pass


def mode() -> str:
    return "http" if BACKEND_URL else "in-process"


# ---------------------------------------------------------------------------
# In-process mode
# ---------------------------------------------------------------------------
def export_streamlit_secrets() -> list[str]:
    """Copy top-level Streamlit secrets (e.g. GEMINI_API_KEY) into os.environ so the backend's
    settings pick them up. Real environment variables win. Returns the names exported."""
    try:
        import streamlit as st

        items = dict(st.secrets)
    except Exception:  # noqa: BLE001 - no secrets file (normal when running locally with .env)
        return []
    exported = []
    for key, value in items.items():
        if isinstance(value, (str, int, float, bool)) and key.upper() not in os.environ:
            os.environ[key.upper()] = str(value)
            exported.append(key.upper())
    return exported


def _backend():
    """Import the backend package lazily (it loads PyTorch and Chroma)."""
    if "app.config" not in sys.modules:
        export_streamlit_secrets()  # must run before settings are first read
    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))
    from app.llm.base import AllProvidersFailed
    from app.llm.router import get_llm
    from app.rag.chat import ChatRequest
    from app.rag.router import get_chat
    from app.rag.store import get_store

    return AllProvidersFailed, get_llm, ChatRequest, get_chat, get_store


def _local_health() -> dict:
    _, get_llm, *_ = _backend()
    return {"status": "ok", "providers": get_llm().status()}


def _local_catalog() -> list[dict]:
    *_, get_store = _backend()
    return get_store().catalog()


def _local_chat(body: dict) -> dict:
    AllProvidersFailed, _, ChatRequest, get_chat, get_store = _backend()
    if get_store().count() == 0:
        raise BackendError("No syllabus has been ingested yet. Run: python -m app.rag.ingest")
    try:
        return get_chat().respond(ChatRequest(**body)).model_dump()
    except AllProvidersFailed as exc:
        raise BackendError(f"All LLM providers are busy or failing. Try again shortly. ({exc})") from exc


# ---------------------------------------------------------------------------
# HTTP mode
# ---------------------------------------------------------------------------
def _request(method: str, path: str, **kwargs):
    import httpx

    try:
        r = httpx.request(method, f"{BACKEND_URL}{path}", timeout=120, **kwargs)
    except httpx.HTTPError as exc:
        raise BackendError(f"Can't reach the backend at {BACKEND_URL}. Is it running? ({exc})") from exc
    if r.status_code >= 400:
        try:
            detail = r.json().get("detail", r.text)
        except ValueError:
            detail = r.text
        raise BackendError(str(detail))
    return r


# ---------------------------------------------------------------------------
# Public API used by the pages
# ---------------------------------------------------------------------------
def health() -> dict:
    return _request("GET", "/health").json() if BACKEND_URL else _local_health()


def rag_catalog() -> list[dict]:
    return _request("GET", "/rag/catalog").json() if BACKEND_URL else _local_catalog()


def rag_chat(message: str, history: list[dict], *, grade: str | None, chapter: str | None) -> dict:
    body = {"message": message, "history": history, "grade": grade, "chapter": chapter}
    if BACKEND_URL:
        return _request("POST", "/rag/chat", json=body).json()
    return _local_chat(body)


# ---------------------------------------------------------------------------
# Question paper (in-process mode loads only app.paper, not PyTorch / Chroma)
# ---------------------------------------------------------------------------
def _paper_backend():
    if "app.config" not in sys.modules:
        export_streamlit_secrets()
    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))
    from app.paper import extract, images, render, schema, validate

    return extract, images, render, schema, validate


def paper_extract(photos: list[bytes]) -> dict:
    """Photos of the pages, in order (already turned the right way up) -> paper dict."""
    if BACKEND_URL:
        files = [("files", (f"page{i + 1}.jpg", data, "image/jpeg")) for i, data in enumerate(photos)]
        return _request("POST", "/paper/extract", files=files).json()
    extract, images, *_ = _paper_backend()
    from app.llm.base import AllProvidersFailed

    if len(photos) > images.MAX_PAGES:
        raise BackendError(f"Up to {images.MAX_PAGES} photos at a time.")
    try:
        prepared = [images.prepare(p) for p in photos]
        return extract.extract_paper(prepared).model_dump()
    except (images.ImageError, extract.ExtractionError) as exc:
        raise BackendError(str(exc)) from exc
    except AllProvidersFailed as exc:
        raise BackendError(f"The photo reader is busy or failing. Try again shortly. ({exc})") from exc


def paper_check(paper: dict) -> list[dict]:
    """Automatic checks: [{"level": "error"|"warning", "where", "message"}]."""
    if BACKEND_URL:
        return _request("POST", "/paper/check", json=paper).json()
    *_, schema, validate = _paper_backend()
    return [i.model_dump() for i in validate.check(schema.Paper.model_validate(paper))]


def paper_render(paper: dict) -> tuple[bytes, str]:
    """The Word file and a file name for it."""
    if BACKEND_URL:
        r = _request("POST", "/paper/render", json=paper)
        name = r.headers.get("content-disposition", "").partition('filename="')[2].rstrip('"')
        return r.content, name or "question_paper.docx"
    _, _, render, schema, _ = _paper_backend()
    model = schema.Paper.model_validate(paper)
    return render.render_docx(model), render.file_name(model)
