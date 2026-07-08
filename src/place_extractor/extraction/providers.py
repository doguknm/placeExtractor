"""LLM provider clients. Provider is chosen by model-name prefix (same convention
as myProjectTeam's dispatcher): "gemini/<model>" → Gemini, anything else → Anthropic.

Each client maps its SDK's transient failures to RetryableLLMError so the retry
loop in LLMExtractor stays provider-agnostic. Non-retryable errors propagate.
"""

from typing import Protocol

import anthropic

from ..config import Settings

_RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504, 529}


class RetryableLLMError(Exception):
    """Transient provider failure — the extractor may retry the batch."""


class LLMClient(Protocol):
    def complete(self, system: str, user: str) -> str: ...


def create_llm_client(settings: Settings) -> LLMClient:
    if settings.llm_model.startswith("gemini/"):
        return GeminiClient(settings)
    return AnthropicClient(settings)


class AnthropicClient:
    def __init__(self, settings: Settings, client: anthropic.Anthropic | None = None):
        self._settings = settings
        self._client = client or anthropic.Anthropic(api_key=settings.anthropic_api_key)

    def complete(self, system: str, user: str) -> str:
        try:
            response = self._client.messages.create(
                model=self._settings.llm_model,
                max_tokens=self._settings.llm_max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
            # Models with adaptive thinking (e.g. claude-sonnet-5) prepend thinking
            # blocks to content — extract text blocks only, never content[0].
            return "".join(
                block.text for block in response.content if block.type == "text"
            )
        except anthropic.APIStatusError as exc:
            if exc.status_code in _RETRYABLE_STATUS:
                raise RetryableLLMError(str(exc)) from exc
            raise
        except anthropic.APIConnectionError as exc:  # includes timeouts
            raise RetryableLLMError(str(exc)) from exc


class GeminiClient:
    def __init__(self, settings: Settings, client=None):
        try:
            from google import genai
            from google.genai import errors, types
        except ImportError as exc:
            raise ImportError(
                'Gemini support requires the optional dependency: pip install "place-extractor[gemini]"'
            ) from exc
        self._errors = errors
        self._types = types
        self._settings = settings
        self._model = settings.llm_model.removeprefix("gemini/")
        self._client = client or genai.Client(api_key=settings.gemini_api_key)

    def complete(self, system: str, user: str) -> str:
        try:
            response = self._client.models.generate_content(
                model=self._model,
                contents=user,
                config=self._types.GenerateContentConfig(
                    system_instruction=system,
                    max_output_tokens=self._settings.llm_max_tokens,
                ),
            )
            return response.text or ""
        except self._errors.APIError as exc:
            if exc.code in _RETRYABLE_STATUS:
                raise RetryableLLMError(str(exc)) from exc
            raise
