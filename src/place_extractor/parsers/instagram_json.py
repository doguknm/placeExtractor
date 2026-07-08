"""Parser for Instagram's "Download your information" JSON export.

Message files live at messages/inbox/<thread>/message_*.json (newer exports nest
this under your_instagram_activity/). Messages are listed newest-first; we sort
ascending so conversations read naturally for the LLM.
"""

import json
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from ..models import NormalizedMessage, StageError

_MIN_TEXT_LEN = 3


def _fix_mojibake(s: str | None) -> str | None:
    """Instagram exports write UTF-8 bytes escaped as latin-1 code points, so
    Turkish text arrives as mojibake ("Ã§" for "ç"). Re-decode; pure-ASCII
    strings pass through unchanged."""
    if s is None:
        return None
    try:
        return s.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return s


class InstagramJsonParser:
    def parse(self, export_path: Path) -> tuple[list[NormalizedMessage], list[StageError]]:
        export_path = Path(export_path)
        if export_path.suffix.lower() == ".zip":
            with tempfile.TemporaryDirectory() as tmp:
                with zipfile.ZipFile(export_path) as zf:
                    zf.extractall(tmp)
                return self._parse_dir(Path(tmp))
        return self._parse_dir(export_path)

    def _parse_dir(self, root: Path) -> tuple[list[NormalizedMessage], list[StageError]]:
        messages: list[NormalizedMessage] = []
        errors: list[StageError] = []
        for file in sorted(root.glob("**/message_*.json")):
            if "inbox" not in file.parts:
                continue
            try:
                data = json.loads(file.read_text(encoding="utf-8"))
                messages.extend(self._parse_thread(data))
            except Exception as exc:
                errors.append(StageError(stage="parse", item=str(file), error=str(exc)))
        messages.sort(key=lambda m: m.sent_at)
        return messages, errors

    def _parse_thread(self, data: dict) -> list[NormalizedMessage]:
        conversation = _fix_mojibake(data.get("title")) or "unknown"
        out: list[NormalizedMessage] = []
        for raw in data.get("messages", []):
            share = raw.get("share") or {}
            text = _fix_mojibake(raw.get("content"))
            shared_url = share.get("link")
            if shared_url is None and (text is None or len(text.strip()) < _MIN_TEXT_LEN):
                continue
            out.append(
                NormalizedMessage(
                    conversation=conversation,
                    sender=_fix_mojibake(raw.get("sender_name")) or "unknown",
                    sent_at=datetime.fromtimestamp(
                        raw.get("timestamp_ms", 0) / 1000, tz=timezone.utc
                    ),
                    text=text,
                    shared_url=shared_url,
                    share_title=_fix_mojibake(share.get("share_text")),
                )
            )
        return out
