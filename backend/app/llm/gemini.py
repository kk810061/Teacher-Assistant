"""Google Gemini provider (google-genai SDK)."""
from __future__ import annotations

from .base import LLMError, Message, Provider, classify_exception


class GeminiProvider(Provider):
    name = "gemini"
    supports_vision = False  # enabled in Phase 3

    def __init__(self, api_key: str, text_model: str, vision_model: str, timeout_s: float):
        from google import genai
        from google.genai import types

        self._types = types
        self._client = genai.Client(
            api_key=api_key, http_options=types.HttpOptions(timeout=int(timeout_s * 1000))
        )
        self.text_model = text_model
        self.vision_model = vision_model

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
        try:
            resp = self._client.models.generate_content(
                model=self.text_model, contents=contents, config=config
            )
        except Exception as exc:  # noqa: BLE001 - SDK raises many types
            raise classify_exception(exc, self.name) from exc
        text = resp.text
        if not text:
            raise LLMError("empty response (possibly blocked by safety filters)", provider=self.name)
        return text
