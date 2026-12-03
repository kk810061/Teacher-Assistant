"""Pull JSON out of LLM output and validate it against a pydantic model."""
from __future__ import annotations

import json
import re
from typing import Callable, TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)

_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


class JSONExtractionError(ValueError):
    pass


def extract_json(text: str):
    """Return the first JSON object/array found in text (handles ``` fences and chatter)."""
    candidates = [m.group(1) for m in _FENCE.finditer(text)] + [text]
    for cand in candidates:
        cand = cand.strip()
        try:
            return json.loads(cand)
        except json.JSONDecodeError:
            pass
        span = _outermost_span(cand)
        if span:
            try:
                return json.loads(cand[span[0] : span[1]])
            except json.JSONDecodeError:
                continue
    raise JSONExtractionError("no valid JSON found in model output")


def _outermost_span(text: str) -> tuple[int, int] | None:
    """Find the first balanced {...} or [...] block, respecting strings."""
    start = next((i for i, c in enumerate(text) if c in "{["), None)
    if start is None:
        return None
    stack: list[str] = []
    in_str = False
    esc = False
    pairs = {"{": "}", "[": "]"}
    for i in range(start, len(text)):
        c = text[i]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
            continue
        if c == '"':
            in_str = True
        elif c in pairs:
            stack.append(pairs[c])
        elif c in "}]":
            if not stack or stack.pop() != c:
                return None
            if not stack:
                return start, i + 1
    return None


def parse_model(
    text: str,
    model: type[T],
    repair: Callable[[str, str], str] | None = None,
) -> T:
    """Parse text into `model`. On failure, call repair(bad_text, error) once and retry."""
    try:
        return model.model_validate(extract_json(text))
    except (JSONExtractionError, ValidationError) as exc:
        if repair is None:
            raise
        fixed = repair(text, str(exc))
        return model.model_validate(extract_json(fixed))
