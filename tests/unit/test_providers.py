from types import SimpleNamespace

import anthropic
import httpx
import pytest

from place_extractor.extraction.providers import (
    AnthropicClient,
    GeminiClient,
    RetryableLLMError,
    create_llm_client,
)


def test_routing_by_model_prefix(settings):
    assert isinstance(create_llm_client(settings), AnthropicClient)
    gemini_settings = settings.model_copy(
        update={"llm_model": "gemini/gemini-2.5-flash", "gemini_api_key": "test-key"}
    )
    client = create_llm_client(gemini_settings)
    assert isinstance(client, GeminiClient)
    assert client._model == "gemini-2.5-flash"


# --- Anthropic ---


class FakeAnthropicRaw:
    def __init__(self, outcome, with_thinking_block=False):
        self._outcome = outcome
        self._with_thinking_block = with_thinking_block
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.kwargs = kwargs
        if isinstance(self._outcome, Exception):
            raise self._outcome
        blocks = []
        if self._with_thinking_block:
            blocks.append(SimpleNamespace(type="thinking", thinking="reasoning..."))
        blocks.append(SimpleNamespace(type="text", text=self._outcome))
        return SimpleNamespace(content=blocks)


def _anthropic_status_error(code):
    request = httpx.Request("POST", "https://api.test")
    return anthropic.APIStatusError(
        f"http {code}", response=httpx.Response(code, request=request), body=None
    )


def test_anthropic_success_passes_model_and_prompts(settings):
    raw = FakeAnthropicRaw('{"places": []}')
    client = AnthropicClient(settings, client=raw)
    assert client.complete("sys", "user") == '{"places": []}'
    assert raw.kwargs["model"] == settings.llm_model
    assert raw.kwargs["system"] == "sys"


def test_anthropic_skips_thinking_blocks(settings):
    """claude-sonnet-5 runs adaptive thinking by default: content[0] is a
    thinking block, and reading .text on it crashes — only text blocks count."""
    raw = FakeAnthropicRaw('{"places": []}', with_thinking_block=True)
    client = AnthropicClient(settings, client=raw)
    assert client.complete("sys", "user") == '{"places": []}'


def test_anthropic_maps_retryable_status(settings):
    client = AnthropicClient(settings, client=FakeAnthropicRaw(_anthropic_status_error(429)))
    with pytest.raises(RetryableLLMError):
        client.complete("sys", "user")


def test_anthropic_maps_connection_error(settings):
    error = anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.test"))
    client = AnthropicClient(settings, client=FakeAnthropicRaw(error))
    with pytest.raises(RetryableLLMError):
        client.complete("sys", "user")


def test_anthropic_non_retryable_propagates(settings):
    client = AnthropicClient(settings, client=FakeAnthropicRaw(_anthropic_status_error(400)))
    with pytest.raises(anthropic.APIStatusError):
        client.complete("sys", "user")


# --- Gemini ---

genai_errors = pytest.importorskip("google.genai.errors")


class FakeGeminiRaw:
    def __init__(self, outcome):
        self._outcome = outcome
        self.models = SimpleNamespace(generate_content=self._generate)

    def _generate(self, **kwargs):
        self.kwargs = kwargs
        if isinstance(self._outcome, Exception):
            raise self._outcome
        return SimpleNamespace(text=self._outcome)


def _gemini_settings(settings):
    return settings.model_copy(
        update={"llm_model": "gemini/gemini-2.5-flash", "gemini_api_key": "test-key"}
    )


def _gemini_api_error(code):
    return genai_errors.APIError(code, {"error": {"message": f"http {code}"}})


def test_gemini_success_strips_prefix_and_sets_system(settings):
    raw = FakeGeminiRaw('{"places": []}')
    client = GeminiClient(_gemini_settings(settings), client=raw)
    assert client.complete("sys", "user") == '{"places": []}'
    assert raw.kwargs["model"] == "gemini-2.5-flash"
    assert raw.kwargs["config"].system_instruction == "sys"
    assert raw.kwargs["contents"] == "user"


def test_gemini_maps_retryable_status(settings):
    client = GeminiClient(_gemini_settings(settings), client=FakeGeminiRaw(_gemini_api_error(429)))
    with pytest.raises(RetryableLLMError):
        client.complete("sys", "user")


def test_gemini_non_retryable_propagates(settings):
    client = GeminiClient(_gemini_settings(settings), client=FakeGeminiRaw(_gemini_api_error(400)))
    with pytest.raises(genai_errors.APIError):
        client.complete("sys", "user")


def test_gemini_empty_response_returns_empty_string(settings):
    client = GeminiClient(_gemini_settings(settings), client=FakeGeminiRaw(None))
    assert client.complete("sys", "user") == ""
