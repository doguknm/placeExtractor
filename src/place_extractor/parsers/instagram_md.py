"""Parser for a Markdown-converted Instagram DM export (single file).

Format (observed from real exports converted to Markdown):

    ##<space>
    <sender>
    ---
    <content lines>
    <timestamp: "Tem 07, 2026 11:56 am">   (Turkish month abbreviations)

Shared posts appear as an attachment notice line ("... bir dosya eki gönderdi." /
"Bir dosya eki gönderdin."), the post caption, the author username, and a markdown
link whose target is the Instagram post/reel URL. Text is plain UTF-8 with markdown
backslash-escapes; the JSON export's mojibake transform does not apply.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from ..models import NormalizedMessage, StageError
from .instagram_json import _MIN_TEXT_LEN

_TURKISH_MONTHS = {
    "oca": 1, "şub": 2, "mar": 3, "nis": 4, "may": 5, "haz": 6,
    "tem": 7, "ağu": 8, "eyl": 9, "eki": 10, "kas": 11, "ara": 12,
}
_TIMESTAMP_RE = re.compile(
    r"^([A-Za-zÇĞİÖŞÜçğıöşü]{3}) (\d{1,2}), (\d{4}) (\d{1,2}):(\d{2}) (am|pm)$"
)
_MD_LINK_RE = re.compile(r"\[[^\]]*\]\((https?://[^)]+)\)")
_ATTACHMENT_NOTICE_RE = re.compile(r"bir dosya eki gönderdi", re.IGNORECASE)
_NOISE_LINES = {"liked a message", "beğenildi"}
_HANDLE_RE = re.compile(r"^[A-Za-z0-9_.]+$")


class InstagramMdParser:
    def parse(self, export_path: Path) -> tuple[list[NormalizedMessage], list[StageError]]:
        export_path = Path(export_path)
        try:
            if export_path.suffix.lower() != ".md":
                raise ValueError("InstagramMdParser expects a single .md file")
            text = export_path.read_text(encoding="utf-8")
            messages = self._parse_md(text, export_path)
        except Exception as exc:
            return [], [StageError(stage="parse", item=str(export_path), error=str(exc))]
        messages.sort(key=lambda m: m.sent_at)
        return messages, []

    def _parse_md(self, text: str, file: Path) -> list[NormalizedMessage]:
        lines = text.splitlines()
        conversation = _conversation_name(lines) or file.stem
        blocks = _split_blocks(lines)
        if not blocks:
            raise ValueError("no Instagram message blocks found")

        messages: list[NormalizedMessage] = []
        for block in blocks:
            message = _parse_block(block, conversation)
            if message is not None:
                messages.append(message)
        return messages


def _conversation_name(lines: list[str]) -> str | None:
    # The header before the first "## " block: a "# " heading followed by the
    # conversation name on its own line.
    for index, line in enumerate(lines):
        if line.startswith("## "):
            return None
        if line.startswith("# "):
            for candidate in lines[index + 1 :]:
                stripped = candidate.strip()
                if stripped:
                    return _unescape(stripped)
            return None
    return None


def _split_blocks(lines: list[str]) -> list[list[str]]:
    blocks: list[list[str]] = []
    current: list[str] | None = None
    for line in lines:
        if line.startswith("## "):
            if current:
                blocks.append(current)
            current = []
            continue
        if current is not None:
            current.append(line)
    if current:
        blocks.append(current)
    return blocks


def _parse_block(block: list[str], conversation: str) -> NormalizedMessage | None:
    content = [line.rstrip() for line in block]
    content = [line for line in content if line.strip()]
    if not content:
        return None

    sender = _unescape(content[0].strip())
    body = content[1:]
    if body and body[0].strip() == "---":
        body = body[1:]
    if not body:
        return None

    sent_at = _parse_timestamp(body[-1].strip())
    if sent_at is not None:
        body = body[:-1]
    else:
        sent_at = datetime.fromtimestamp(0, tz=timezone.utc)

    shared_url: str | None = None
    is_attachment = False
    text_lines: list[str] = []
    caption_lines: list[str] = []
    for line in body:
        stripped = line.strip()
        link_match = _MD_LINK_RE.search(stripped)
        if link_match and shared_url is None and _is_instagram_post_url(link_match.group(1)):
            shared_url = link_match.group(1)
            # The line immediately preceding the post link is the poster's
            # @handle (e.g. "onursnkrdslr"), not part of the caption.
            if caption_lines and _HANDLE_RE.match(caption_lines[-1]):
                caption_lines.pop()
            continue
        if _ATTACHMENT_NOTICE_RE.search(stripped):
            is_attachment = True
            continue
        if stripped.casefold() in _NOISE_LINES:
            continue
        if shared_url is not None and " " not in stripped:
            # A stray reaction artifact after the link line (e.g. "❤aysem"),
            # not part of the caption.
            continue
        cleaned = _unescape(stripped)
        if is_attachment:
            caption_lines.append(cleaned)
        else:
            text_lines.append(cleaned)

    text = " ".join(text_lines).strip() or None
    share_title = " ".join(caption_lines).strip() or None
    if shared_url is None and (text is None or len(text) < _MIN_TEXT_LEN):
        return None

    return NormalizedMessage(
        conversation=conversation,
        sender=sender,
        sent_at=sent_at,
        text=text,
        shared_url=shared_url,
        share_title=share_title,
    )


def _parse_timestamp(raw: str) -> datetime | None:
    match = _TIMESTAMP_RE.match(raw)
    if match is None:
        return None
    month = _TURKISH_MONTHS.get(match.group(1).casefold())
    if month is None:
        return None
    day, year = int(match.group(2)), int(match.group(3))
    hour, minute = int(match.group(4)) % 12, int(match.group(5))
    if match.group(6) == "pm":
        hour += 12
    try:
        return datetime(year, month, day, hour, minute, tzinfo=timezone.utc)
    except ValueError:
        return None


def _is_instagram_post_url(url: str) -> bool:
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    parts = [part for part in parsed.path.split("/") if part]
    return host.endswith("instagram.com") and len(parts) >= 2 and parts[0] in {"p", "reel", "tv"}


def _unescape(value: str) -> str:
    return re.sub(r"\\([\\`*_{}\[\]()#+\-.!<>])", r"\1", value)
