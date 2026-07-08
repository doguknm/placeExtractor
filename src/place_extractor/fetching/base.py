from typing import Protocol

from ..models import StageError


class PostFetcher(Protocol):
    """Extension point for resolving shared post URLs into caption text."""

    def fetch(self, shared_url: str) -> tuple[str | None, StageError | None]:
        """Return fetched caption text or a non-fatal fetch error.

        Expected fetch failures are returned as StageError instead of raised.
        """
        ...
