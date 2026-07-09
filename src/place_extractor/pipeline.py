"""Orchestrates parse -> fetch -> extract -> resolve. Stateless: file in, result out."""

from pathlib import Path
from urllib.parse import urlparse

from .config import Settings
from .extraction.llm_extractor import LLMExtractor
from .fetching.base import PostFetcher
from .fetching.instagram_post import InstagramPostFetcher
from .models import ExtractionResult, ResolvedPlace, RunStats, StageError
from .parsers.base import MessageParser
from .parsers.instagram_html import InstagramHtmlParser
from .parsers.instagram_json import InstagramJsonParser
from .parsers.instagram_md import InstagramMdParser
from .resolution.base import PlaceResolver
from .resolution.google_places import GooglePlacesResolver
from .tagging import TaggingRule, apply_rules, build_rule_hints


def run(
    export_path: Path,
    city_hint: str | None = None,
    settings: Settings | None = None,
    extractor: LLMExtractor | None = None,
    resolver: PlaceResolver | None = None,
    post_fetcher: PostFetcher | None = None,
    seen_links: set[str] | None = None,
    rules: list[TaggingRule] | None = None,
) -> ExtractionResult:
    settings = settings or Settings()
    active_rules = rules or []
    system_prompt = None
    if active_rules:
        from .extraction.prompts import SYSTEM_PROMPT

        system_prompt = SYSTEM_PROMPT + build_rule_hints(active_rules)
    extractor = extractor or (
        LLMExtractor(settings, system_prompt=system_prompt) if system_prompt else LLMExtractor(settings)
    )
    resolver = resolver or GooglePlacesResolver(settings)
    post_fetcher = post_fetcher or InstagramPostFetcher(settings)

    parser = _parser_for(export_path)
    messages, errors = parser.parse(export_path)
    messages_parsed = len(messages)
    messages = _filter_seen_links(messages, seen_links)
    messages, fetch_errors = _fetch_captions(messages, post_fetcher, seen_links)
    errors.extend(fetch_errors)

    candidates, extract_errors = extractor.extract(messages)
    candidates = apply_rules(candidates, active_rules)
    errors.extend(extract_errors)

    places: list[ResolvedPlace] = []
    failures = 0
    seen: set[str] = set()
    for candidate in candidates:
        try:
            place = resolver.resolve(candidate, city_hint=city_hint)
        except Exception as exc:
            errors.append(StageError(stage="resolve", item=candidate.name, error=str(exc)))
            failures += 1
            continue
        if place.place_id is None:
            failures += 1
        key = place.place_id or candidate.source.shared_url or candidate.name.lower()
        if key in seen:
            continue
        seen.add(key)
        places.append(place)

    return ExtractionResult(
        places=places,
        stats=RunStats(
            messages_parsed=messages_parsed,
            candidates_extracted=len(candidates),
            places_resolved=sum(1 for p in places if p.place_id),
            resolution_failures=failures,
        ),
        errors=errors,
    )


def _parser_for(export_path: Path) -> MessageParser:
    suffix = Path(export_path).suffix.lower()
    if suffix in {".html", ".htm"}:
        return InstagramHtmlParser()
    if suffix == ".md":
        return InstagramMdParser()
    return InstagramJsonParser()


def _filter_seen_links(messages, seen_links: set[str] | None):
    if not seen_links:
        return messages
    seen = {_normalize_link(link) for link in seen_links}
    return [
        message
        for message in messages
        if not message.shared_url or _normalize_link(message.shared_url) not in seen
    ]


def _fetch_captions(messages, post_fetcher: PostFetcher, seen_links: set[str] | None):
    out = []
    errors: list[StageError] = []
    for message in messages:
        if not message.shared_url or not _is_instagram_post_url(message.shared_url):
            out.append(message)
            continue
        caption = None
        try:
            caption, error = post_fetcher.fetch(message.shared_url)
        except Exception as exc:
            error = StageError(stage="fetch", item=message.shared_url, error=str(exc))
        if error is not None:
            errors.append(error)
        if seen_links is not None:
            seen_links.add(_normalize_link(message.shared_url))
        if caption:
            message = message.model_copy(update={"fetched_caption": caption})
        out.append(message)
    return out, errors


def _is_instagram_post_url(url: str) -> bool:
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    parts = [part for part in parsed.path.split("/") if part]
    return host.endswith("instagram.com") and len(parts) >= 2 and parts[0] in {"p", "reel", "tv"}


def _normalize_link(url: str) -> str:
    parsed = urlparse(url.strip())
    path = parsed.path.rstrip("/")
    return f"{parsed.netloc.lower()}{path}"


