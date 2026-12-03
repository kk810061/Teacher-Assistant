"""Provider interface shared by all LLM backends."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal

Role = Literal["system", "user", "assistant"]

# HTTP status codes worth retrying / falling through on.
RETRYABLE_STATUS = {408, 409, 425, 429, 500, 502, 503, 504}


@dataclass(frozen=True)
class Message:
    role: Role
    content: str


class LLMError(Exception):
    """A provider call failed."""

    def __init__(self, message: str, *, provider: str = "", retryable: bool = False):
        super().__init__(message)
        self.provider = provider
        self.retryable = retryable


class AllProvidersFailed(LLMError):
    def __init__(self, errors: dict[str, str]):
        detail = "; ".join(f"{p}: {e}" for p, e in errors.items()) or "no providers configured"
        super().__init__(f"All LLM providers failed ({detail})")
        self.errors = errors


class Provider(ABC):
    name: str = "base"
    supports_vision: bool = False

    @abstractmethod
    def generate_text(
        self, messages: list[Message], *, json_mode: bool = False, temperature: float = 0.2
    ) -> str: ...

    def generate_vision(
        self,
        prompt: str,
        images: list[bytes],
        *,
        json_mode: bool = False,
        temperature: float = 0.0,
    ) -> str:
        # Vision support is added with the question paper feature (Phase 3).
        raise LLMError(f"{self.name}: vision not implemented yet", provider=self.name)


def classify_exception(exc: Exception, provider: str) -> LLMError:
    """Map an SDK exception to LLMError, deciding whether it is worth retrying."""
    if isinstance(exc, LLMError):
        return exc
    status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    try:
        status = int(status) if status is not None else None
    except (TypeError, ValueError):
        status = None
    name = type(exc).__name__.lower()
    retryable = (
        (status in RETRYABLE_STATUS)
        or "timeout" in name
        or "connection" in name
        or "ratelimit" in name
    )
    label = f"HTTP {status}" if status else type(exc).__name__
    return LLMError(f"{label}: {exc}", provider=provider, retryable=retryable)
