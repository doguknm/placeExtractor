import re
from html import unescape

import httpx

from ..config import Settings
from ..models import StageError

# oEmbed's response schema has no location-tag field (verified against real
# tagged posts) — a place's location, when present, must come from caption
# text alone. Capturing the structured tag needs an authenticated Graph API
# call, out of ADR 0005's unauthenticated-only scope.
OEMBED_URL = "https://www.instagram.com/api/v1/oembed/"
_META_RE = re.compile(
    r'<meta\s+(?:property|name)=["\'](?:og:description|description)["\']\s+content=["\']([^"\']+)["\']',
    re.IGNORECASE,
)


class InstagramPostFetcher:
    def __init__(self, settings: Settings, client: httpx.Client | None = None):
        self._settings = settings
        self._client = client or httpx.Client(timeout=10.0)

    def fetch(self, shared_url: str) -> tuple[str | None, StageError | None]:
        try:
            response = self._client.get(OEMBED_URL, params={"url": shared_url})
            response.raise_for_status()
            title = _clean_caption(response.json().get("title"))
            if title:
                return title, None

            page = self._client.get(shared_url)
            page.raise_for_status()
            caption = _caption_from_page(page.text)
            if caption:
                return caption, None
            raise ValueError("no caption found in oEmbed title or page metadata")
        except Exception as exc:
            return None, StageError(stage="fetch", item=shared_url, error=str(exc))


def _caption_from_page(html: str) -> str | None:
    match = _META_RE.search(html)
    if match is None:
        return None
    return _clean_caption(unescape(match.group(1)))


def _clean_caption(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = " ".join(value.split())
    return cleaned or None
