import re
from typing import Literal

from pydantic import BaseModel

from .models import PlaceCandidate


class TaggingRule(BaseModel):
    """Plain-data rule shape; no SQLite or FastAPI dependency."""

    rule_type: Literal["keyword", "regex"]
    pattern: str
    field: str
    action: Literal["set_category", "add_keyword", "boost_confidence"]
    value: str | None = None


def apply_rules(candidates: list[PlaceCandidate], rules: list[TaggingRule]) -> list[PlaceCandidate]:
    """Apply approved rules after LLM extraction and before place resolution."""

    if not rules:
        return candidates

    tagged: list[PlaceCandidate] = []
    for candidate in candidates:
        updated = candidate.model_copy(deep=True)
        haystack = _candidate_haystack(updated)
        for rule in rules:
            if not _matches(rule, haystack):
                continue
            if rule.action == "set_category":
                updated.category_hint = rule.value
            elif rule.action == "add_keyword" and rule.value:
                if rule.value not in updated.keywords:
                    updated.keywords.append(rule.value)
            elif rule.action == "boost_confidence":
                updated.confidence = min(1.0, updated.confidence + 0.1)
        tagged.append(updated)
    return tagged


def build_rule_hints(rules: list[TaggingRule]) -> str:
    """Render approved rules as prompt hints for extraction."""

    if not rules:
        return ""

    lines = [
        "",
        "Approved extraction-rule hints:",
        "Use these reviewer-approved hints when they match the fenced message content.",
    ]
    for rule in rules:
        value = f" value={rule.value!r}" if rule.value is not None else ""
        lines.append(
            f"- {rule.rule_type} pattern={rule.pattern!r}: "
            f"{rule.action} on {rule.field}{value}."
        )
    return "\n".join(lines)


def _candidate_haystack(candidate: PlaceCandidate) -> str:
    source = candidate.source
    parts = [
        candidate.name,
        candidate.city_hint,
        candidate.category_hint,
        " ".join(candidate.keywords),
        candidate.user_comment,
        source.conversation,
        source.sender,
        source.text,
        source.shared_url,
        source.share_title,
    ]
    return "\n".join(part for part in parts if part)


def _matches(rule: TaggingRule, haystack: str) -> bool:
    if rule.rule_type == "keyword":
        return rule.pattern.casefold() in haystack.casefold()
    return re.search(rule.pattern, haystack, flags=re.IGNORECASE) is not None
