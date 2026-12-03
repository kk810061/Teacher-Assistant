"""Fallback router: tries providers in order with retries, cooldowns and a dev cache."""
from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from tenacity import (
    RetryError,
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from ..config import Settings, get_settings
from .base import AllProvidersFailed, LLMError, Message, Provider

log = logging.getLogger(__name__)


@dataclass
class LLMResult:
    text: str
    provider: str
    cached: bool = False


class DiskCache:
    def __init__(self, directory: Path):
        self.dir = directory
        self.dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def key(payload: dict) -> str:
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

    def get(self, key: str) -> dict | None:
        path = self.dir / f"{key}.json"
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                return None
        return None

    def set(self, key: str, value: dict) -> None:
        (self.dir / f"{key}.json").write_text(json.dumps(value), encoding="utf-8")


class LLMRouter:
    def __init__(
        self,
        providers: list[Provider],
        *,
        retries_per_provider: int = 2,
        cooldown_s: float = 60.0,
        cache: DiskCache | None = None,
        backoff_max_s: float = 8.0,
    ):
        self.providers = providers
        self.retries = max(1, retries_per_provider)
        self.cooldown_s = cooldown_s
        self.cache = cache
        self.backoff_max_s = backoff_max_s
        self._cooldown_until: dict[str, float] = {}
        self._lock = threading.Lock()

    # ---- public API -------------------------------------------------------
    def text(
        self, messages: list[Message], *, json_mode: bool = False, temperature: float = 0.2
    ) -> LLMResult:
        payload = {
            "kind": "text",
            "messages": [[m.role, m.content] for m in messages],
            "json": json_mode,
            "t": temperature,
        }
        return self._run(
            payload,
            lambda p: p.generate_text(messages, json_mode=json_mode, temperature=temperature),
            needs_vision=False,
        )

    def vision(
        self, prompt: str, images: list[bytes], *, json_mode: bool = False, temperature: float = 0.0
    ) -> LLMResult:
        payload = {
            "kind": "vision",
            "prompt": prompt,
            "images": [hashlib.sha256(b).hexdigest() for b in images],
            "json": json_mode,
            "t": temperature,
        }
        return self._run(
            payload,
            lambda p: p.generate_vision(prompt, images, json_mode=json_mode, temperature=temperature),
            needs_vision=True,
        )

    def status(self) -> list[dict]:
        now = time.monotonic()
        return [
            {
                "name": p.name,
                "supports_vision": p.supports_vision,
                "cooldown_remaining_s": max(0.0, round(self._cooldown_until.get(p.name, 0) - now, 1)),
            }
            for p in self.providers
        ]

    # ---- internals --------------------------------------------------------
    def _run(self, payload: dict, call, *, needs_vision: bool) -> LLMResult:
        key = DiskCache.key(payload) if self.cache else None
        if self.cache and key:
            hit = self.cache.get(key)
            if hit:
                return LLMResult(text=hit["text"], provider=hit["provider"], cached=True)

        errors: dict[str, str] = {}
        candidates = [p for p in self.providers if p.supports_vision or not needs_vision]
        if not candidates:
            raise AllProvidersFailed({"router": "no provider supports this request"})

        for provider in candidates:
            remaining = self._cooldown_remaining(provider.name)
            if remaining > 0:
                errors[provider.name] = f"cooling down ({remaining:.0f}s left)"
                continue
            try:
                text = self._call_with_retry(provider, call)
            except LLMError as exc:
                errors[provider.name] = str(exc)
                if exc.retryable:
                    self._start_cooldown(provider.name)
                log.warning("LLM provider %s failed: %s", provider.name, exc)
                continue
            model = getattr(provider, "last_model", None)
            label = f"{provider.name}/{model}" if model else provider.name
            log.info("LLM request served by %s", label)
            if self.cache and key:
                self.cache.set(key, {"text": text, "provider": label})
            return LLMResult(text=text, provider=label)

        raise AllProvidersFailed(errors)

    def _call_with_retry(self, provider: Provider, call) -> str:
        @retry(
            stop=stop_after_attempt(self.retries),
            wait=wait_exponential(multiplier=1, min=1, max=self.backoff_max_s),
            retry=retry_if_exception(lambda e: isinstance(e, LLMError) and e.retryable),
            reraise=True,
        )
        def _attempt() -> str:
            return call(provider)

        try:
            return _attempt()
        except RetryError as exc:  # pragma: no cover - reraise=True makes this rare
            raise exc.last_attempt.exception()  # type: ignore[misc]

    def _cooldown_remaining(self, name: str) -> float:
        with self._lock:
            return self._cooldown_until.get(name, 0) - time.monotonic()

    def _start_cooldown(self, name: str) -> None:
        with self._lock:
            self._cooldown_until[name] = time.monotonic() + self.cooldown_s


def build_providers(settings: Settings) -> list[Provider]:
    from .gemini import GeminiProvider
    from .openai_compat import groq_provider, openrouter_provider

    providers: list[Provider] = []
    for name in settings.providers:
        if name == "gemini" and settings.gemini_api_key:
            providers.append(
                GeminiProvider(
                    settings.gemini_api_key,
                    settings.gemini_text_model,
                    settings.gemini_vision_model,
                    settings.llm_timeout_s,
                )
            )
        elif name == "groq" and settings.groq_api_key:
            providers.append(
                groq_provider(
                    settings.groq_api_key,
                    settings.groq_text_model,
                    settings.groq_vision_model,
                    settings.llm_timeout_s,
                )
            )
        elif name == "openrouter" and settings.openrouter_api_key:
            providers.append(
                openrouter_provider(
                    settings.openrouter_api_key,
                    settings.openrouter_text_model,
                    settings.openrouter_vision_model,
                    settings.llm_timeout_s,
                )
            )
    return providers


@lru_cache
def get_llm() -> LLMRouter:
    settings = get_settings()
    providers = build_providers(settings)
    if not providers:
        log.warning("No LLM providers configured: set at least one API key in .env")
    cache = DiskCache(settings.cache_dir / "llm") if settings.llm_cache_enabled else None
    return LLMRouter(
        providers,
        retries_per_provider=settings.llm_retries_per_provider,
        cooldown_s=settings.llm_cooldown_s,
        cache=cache,
    )
