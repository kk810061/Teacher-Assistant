"""Google Gemini provider (google-genai SDK).

Model settings accept a comma-separated list ("gemini-4-hydrogen,gemini-3.8-flash"):
free-tier rate limits are per model, so on a rate limit / unavailable model the next
one is tried before the router falls through to another provider.
"""
from __future__ import annotations

import logging

from .base import LLMError, Message, Provider, classify_exception

log = logging.getLogger(__name__)

# Errors that make the next model in the list worth trying: rate limit, overload,
# or model not found / no longer served.
_TRY_NEXT_MODEL = {404, 429, 500, 503}


def parse_models(value: str) -> list[str]:
    return [m.strip() for m in value.split(",") if m.strip()]


def _mime(data: bytes) -> str:
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return "image/jpeg"


class GeminiProvider(Provider):
    name = "gemini"
    supports_vision = True

    def __init__(self, api_key: str, text_model: str, vision_model: str, timeout_s: float):
        from google import genai
        from google.genai import types

        self._types = types
        self._client = genai.Client(
            api_key=api_key, http_options=types.HttpOptions(timeout=int(timeout_s * 1000))
        )
        self.text_models = parse_models(text_model)
        self.vision_models = parse_models(vision_model)
        if not self.text_models:
            raise ValueError("GEMINI_TEXT_MODEL is empty")
        self.last_model: str | None = None

    def generate_text(
        self, messages: list[Message], *, json_mode: bool = False, temperature: float = 0.2
    ) -> str:
        t = self._types
        system = "\n\n".join(m.content for m in messages if m.role == "system") or None
        contents = [
            t.Content(role="model" if m.role == "assistant" else "user", parts=[t.Part(text=m.content)])
            for m in messages
            if m.role != "system"
        ]
        config = t.GenerateContentConfig(
            system_instruction=system,
            temperature=temperature,
            response_mime_type="application/json" if json_mode else None,
        )
        return self._generate(self.text_models, contents, config)

    def generate_vision(
        self, prompt: str, images: list[bytes], *, json_mode: bool = False, temperature: float = 0.0
    ) -> str:
        t = self._types
        parts = [t.Part.from_bytes(data=img, mime_type=_mime(img)) for img in images]
        contents = [t.Content(role="user", parts=[*parts, t.Part(text=prompt)])]
        config = t.GenerateContentConfig(
            temperature=temperature,
            response_mime_type="application/json" if json_mode else None,
        )
        return self._generate(self.vision_models or self.text_models, contents, config)

    def _generate(self, models: list[str], contents, config) -> str:
        last_err: LLMError | None = None
        for model in models:
            try:
                resp = self._client.models.generate_content(model=model, contents=contents, config=config)
            except Exception as exc:  # noqa: BLE001 - SDK raises many types
                err = classify_exception(exc, self.name)
                status = getattr(exc, "code", None) or getattr(exc, "status_code", None)
                # Overload, rate limit, missing model, or a timeout/connection error: another model
                # may answer at once, so move on rather than letting the router retry this one.
                if (status in _TRY_NEXT_MODEL or err.retryable) and model != models[-1]:
                    log.warning("gemini model %s failed (%s); trying next model", model, err)
                    last_err = err
                    continue
                raise err from exc
            text = resp.text
            if not text:
                raise LLMError(f"{model}: empty response (possibly blocked by safety filters)",
                               provider=self.name)
            self.last_model = model
            return text
        raise last_err or LLMError("no Gemini model configured", provider=self.name)
