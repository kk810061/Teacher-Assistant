"""Providers that speak the OpenAI chat-completions API: Groq and OpenRouter."""
from __future__ import annotations

from .base import LLMError, Message, Provider, classify_exception


class OpenAICompatProvider(Provider):
    supports_vision = False  # enabled in Phase 3

    def __init__(
        self,
        *,
        name: str,
        base_url: str,
        api_key: str,
        text_model: str,
        vision_model: str,
        timeout_s: float,
        json_mode_supported: bool = True,
        extra_headers: dict[str, str] | None = None,
    ):
        from openai import OpenAI

        self.name = name
        # max_retries=0: retries are handled by the router so fallback stays fast.
        self._client = OpenAI(
            base_url=base_url,
            api_key=api_key,
            timeout=timeout_s,
            max_retries=0,
            default_headers=extra_headers,
        )
        self.text_model = text_model
        self.vision_model = vision_model
        self.json_mode_supported = json_mode_supported

    def generate_text(
        self, messages: list[Message], *, json_mode: bool = False, temperature: float = 0.2
    ) -> str:
        kwargs = {}
        if json_mode and self.json_mode_supported:
            kwargs["response_format"] = {"type": "json_object"}
        try:
            resp = self._client.chat.completions.create(
                model=self.text_model,
                messages=[{"role": m.role, "content": m.content} for m in messages],
                temperature=temperature,
                **kwargs,
            )
        except Exception as exc:  # noqa: BLE001
            raise classify_exception(exc, self.name) from exc
        if not resp.choices or not resp.choices[0].message.content:
            raise LLMError("empty response", provider=self.name, retryable=True)
        return resp.choices[0].message.content


def groq_provider(api_key: str, text_model: str, vision_model: str, timeout_s: float):
    return OpenAICompatProvider(
        name="groq",
        base_url="https://api.groq.com/openai/v1",
        api_key=api_key,
        text_model=text_model,
        vision_model=vision_model,
        timeout_s=timeout_s,
    )


def openrouter_provider(api_key: str, text_model: str, vision_model: str, timeout_s: float):
    return OpenAICompatProvider(
        name="openrouter",
        base_url="https://openrouter.ai/api/v1",
        api_key=api_key,
        text_model=text_model,
        vision_model=vision_model,
        timeout_s=timeout_s,
        # Not every free model honours response_format; json_utils parses defensively.
        json_mode_supported=False,
        extra_headers={"X-Title": "Exam & Syllabus Assistant"},
    )
