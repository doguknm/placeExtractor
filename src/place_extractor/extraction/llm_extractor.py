import json
import re
import time

from ..config import Settings
from ..models import NormalizedMessage, PlaceCandidate, StageError
from .prompts import SYSTEM_PROMPT, build_user_prompt
from .providers import LLMClient, RetryableLLMError, create_llm_client

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$")


class LLMExtractor:
    def __init__(
        self,
        settings: Settings,
        client: LLMClient | None = None,
        system_prompt: str = SYSTEM_PROMPT,
    ):
        self._settings = settings
        self._client = client or create_llm_client(settings)
        self._system_prompt = system_prompt

    def extract(
        self, messages: list[NormalizedMessage]
    ) -> tuple[list[PlaceCandidate], list[StageError]]:
        candidates: list[PlaceCandidate] = []
        errors: list[StageError] = []
        batch_size = self._settings.llm_batch_size
        for start in range(0, len(messages), batch_size):
            batch = messages[start : start + batch_size]
            try:
                raw = self._call_with_retry(batch)
            except Exception as exc:
                errors.append(
                    StageError(stage="extract", item=f"batch:{start}", error=str(exc))
                )
                continue
            batch_candidates, batch_errors = self._parse_response(raw, batch, start)
            candidates.extend(batch_candidates)
            errors.extend(batch_errors)
        return candidates, errors

    def _call_with_retry(self, batch: list[NormalizedMessage]) -> str:
        delay = 1.0
        last_exc: Exception | None = None
        user_prompt = build_user_prompt(batch)
        for _ in range(self._settings.llm_max_retries):
            try:
                return self._client.complete(self._system_prompt, user_prompt)
            except RetryableLLMError as exc:
                last_exc = exc
            time.sleep(delay)
            delay *= 2
        raise last_exc  # type: ignore[misc]

    def _parse_response(
        self, raw: str, batch: list[NormalizedMessage], batch_start: int
    ) -> tuple[list[PlaceCandidate], list[StageError]]:
        candidates: list[PlaceCandidate] = []
        errors: list[StageError] = []
        try:
            data = json.loads(_FENCE_RE.sub("", raw.strip()))
        except json.JSONDecodeError as exc:
            return [], [
                StageError(stage="extract", item=f"batch:{batch_start}", error=f"bad JSON: {exc}")
            ]
        for entry in data.get("places", []):
            try:
                idx = int(entry["source_index"])
                if not 0 <= idx < len(batch):
                    raise ValueError(f"source_index {idx} out of range")
                candidates.append(
                    PlaceCandidate(
                        name=entry["name"],
                        city_hint=entry.get("city_hint"),
                        category_hint=entry.get("category_hint"),
                        keywords=entry.get("keywords") or [],
                        user_comment=entry.get("user_comment"),
                        source=batch[idx],
                        confidence=float(entry.get("confidence", 0.0)),
                    )
                )
            except Exception as exc:
                errors.append(
                    StageError(stage="extract", item=str(entry.get("name", entry)), error=str(exc))
                )
        return candidates, errors
