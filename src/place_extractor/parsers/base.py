from pathlib import Path
from typing import Protocol

from ..models import NormalizedMessage, StageError


class MessageParser(Protocol):
    """Extension point: Instagram JSON today; WhatsApp/Telegram exports or a
    Graph API adapter can implement the same protocol later (ADR 0001)."""

    def parse(self, export_path: Path) -> tuple[list[NormalizedMessage], list[StageError]]:
        """Parse an export (directory or .zip) into normalized messages.

        Per-file failures are returned as StageErrors, never raised.
        """
        ...
