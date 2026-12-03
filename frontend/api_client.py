"""Thin HTTP client for the FastAPI backend."""
from __future__ import annotations

import os

import httpx

BACKEND_URL = os.environ.get("BACKEND_URL", "http://127.0.0.1:8000")


class BackendError(Exception):
    pass


def _request(method: str, path: str, **kwargs):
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


def health() -> dict:
    return _request("GET", "/health").json()


def rag_units() -> list[dict]:
    return _request("GET", "/rag/units").json()


def rag_chat(message: str, history: list[dict], unit: str | None, mode: str,
             num_questions: int = 5, difficulty: str = "mixed") -> dict:
    return _request("POST", "/rag/chat", json={
        "message": message,
        "history": history,
        "unit": unit,
        "mode": mode,
        "num_questions": num_questions,
        "difficulty": difficulty,
    }).json()
