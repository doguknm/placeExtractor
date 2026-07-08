"""Parser for a single Instagram "Download your information" HTML message file.

The backend lane's input decision is one hand-picked HTML file at a time. The
official export markup uses stable-ish class names for message blocks today
(`_a6-g`) and field children (`_a6-h`, `_a6-p`, `_a6-o`), so this parser keeps
the extraction narrow and returns StageError instead of raising on bad input.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

from ..models import NormalizedMessage, StageError
from .instagram_json import _MIN_TEXT_LEN


@dataclass
class _Node:
    tag: str
    attrs: dict[str, str] = field(default_factory=dict)
    children: list["_Node | str"] = field(default_factory=list)

    def has_class(self, class_name: str) -> bool:
        return class_name in self.attrs.get("class", "").split()


class _TreeBuilder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = _Node("document")
        self._stack = [self.root]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = _Node(tag, {key: value or "" for key, value in attrs})
        self._stack[-1].children.append(node)
        self._stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._stack[-1].children.append(_Node(tag, {key: value or "" for key, value in attrs}))

    def handle_endtag(self, tag: str) -> None:
        for index in range(len(self._stack) - 1, 0, -1):
            if self._stack[index].tag == tag:
                del self._stack[index:]
                return

    def handle_data(self, data: str) -> None:
        if data:
            self._stack[-1].children.append(data)


class InstagramHtmlParser:
    def parse(self, export_path: Path) -> tuple[list[NormalizedMessage], list[StageError]]:
        export_path = Path(export_path)
        try:
            if export_path.suffix.lower() not in {".html", ".htm"}:
                raise ValueError("InstagramHtmlParser expects a single .html file")
            html = export_path.read_text(encoding="utf-8")
            messages = self._parse_html(html, export_path)
        except Exception as exc:
            return [], [StageError(stage="parse", item=str(export_path), error=str(exc))]
        messages.sort(key=lambda m: m.sent_at)
        return messages, []

    def _parse_html(self, html: str, file: Path) -> list[NormalizedMessage]:
        parser = _TreeBuilder()
        parser.feed(html)
        conversation = _first_text_by_tag(parser.root, "h1") or file.parent.name or file.stem
        blocks = _find_by_class(parser.root, "_a6-g")
        if not blocks:
            raise ValueError("no Instagram message blocks found")

        messages: list[NormalizedMessage] = []
        for block in blocks:
            sender = _first_text_by_class(block, "_a6-h") or "unknown"
            raw_content = _first_by_class(block, "_a6-p")
            timestamp = _first_text_by_class(block, "_a6-o")
            if raw_content is None or not timestamp:
                continue

            shared_url = _first_instagram_post_href(raw_content)
            share_title = _share_title(raw_content, shared_url)
            text = _message_text(raw_content, share_title)
            if shared_url is None and (text is None or len(text.strip()) < _MIN_TEXT_LEN):
                continue

            messages.append(
                NormalizedMessage(
                    conversation=conversation,
                    sender=sender,
                    sent_at=_parse_timestamp(timestamp),
                    text=text,
                    shared_url=shared_url,
                    share_title=share_title,
                )
            )
        return messages


def _walk(node: _Node):
    yield node
    for child in node.children:
        if isinstance(child, _Node):
            yield from _walk(child)


def _find_by_class(node: _Node, class_name: str) -> list[_Node]:
    return [item for item in _walk(node) if item.has_class(class_name)]


def _first_by_class(node: _Node, class_name: str) -> _Node | None:
    matches = _find_by_class(node, class_name)
    return matches[0] if matches else None


def _text_lines(node: _Node, *, include_anchor_text: bool = True) -> list[str]:
    lines: list[str] = []

    def collect(item: _Node | str, in_anchor: bool = False) -> None:
        if isinstance(item, str):
            text = " ".join(item.split())
            if text and (include_anchor_text or not in_anchor):
                lines.append(text)
            return
        if item.tag == "br":
            return
        for child in item.children:
            collect(child, in_anchor or item.tag == "a")

    collect(node)
    return lines


def _text_content(node: _Node, *, include_anchor_text: bool = True) -> str:
    return " ".join(_text_lines(node, include_anchor_text=include_anchor_text)).strip()


def _first_text_by_class(node: _Node, class_name: str) -> str | None:
    child = _first_by_class(node, class_name)
    if child is None:
        return None
    return _text_content(child) or None


def _first_text_by_tag(node: _Node, tag: str) -> str | None:
    for item in _walk(node):
        if item.tag == tag:
            return _text_content(item) or None
    return None


def _first_instagram_post_href(node: _Node) -> str | None:
    for item in _walk(node):
        if item.tag != "a":
            continue
        href = item.attrs.get("href")
        if href and _is_instagram_post_url(href):
            return href
    return None


def _is_instagram_post_url(url: str) -> bool:
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    parts = [part for part in parsed.path.split("/") if part]
    return host.endswith("instagram.com") and len(parts) >= 2 and parts[0] in {"p", "reel", "tv"}


def _share_title(node: _Node, shared_url: str | None) -> str | None:
    if not shared_url:
        return None
    for item in _walk(node):
        if item.tag != "a" or item.attrs.get("href") != shared_url:
            continue
        text = _text_content(item)
        if text and text != shared_url and not _is_instagram_post_url(text):
            return text
    return None


def _message_text(node: _Node, share_title: str | None) -> str | None:
    lines = [
        line
        for line in _text_lines(node, include_anchor_text=False)
        if not _is_instagram_post_url(line) and line != share_title
    ]
    text = " ".join(lines).strip()
    return text or None


def _parse_timestamp(raw: str) -> datetime:
    cleaned = " ".join(raw.replace("\u202f", " ").split())
    for fmt in (
        "%b %d, %Y, %I:%M %p",
        "%b %d, %Y %I:%M %p",
        "%B %d, %Y, %I:%M %p",
        "%B %d, %Y %I:%M %p",
        "%Y-%m-%dT%H:%M:%S%z",
        "%Y-%m-%d %H:%M:%S",
    ):
        try:
            parsed = datetime.strptime(cleaned, fmt)
        except ValueError:
            continue
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    parsed = datetime.fromisoformat(cleaned)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)
