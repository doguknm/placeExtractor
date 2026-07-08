"""The data contract. Host projects store ResolvedPlace records; nothing here touches a DB."""

from datetime import datetime

from pydantic import BaseModel, Field

CONTRACT_VERSION = "1"


class NormalizedMessage(BaseModel):
    """One chat message after parsing, common to all export formats."""

    conversation: str
    sender: str
    sent_at: datetime
    text: str | None = None
    shared_url: str | None = None
    share_title: str | None = None
    # Populated by the optional live caption fetch stage, never by parsers.
    fetched_caption: str | None = None


class PlaceCandidate(BaseModel):
    """A place mention extracted by the LLM, not yet confirmed against a POI provider."""

    name: str
    city_hint: str | None = None
    category_hint: str | None = None
    keywords: list[str] = Field(default_factory=list)
    user_comment: str | None = None
    source: NormalizedMessage
    confidence: float = 0.0


class ResolvedPlace(BaseModel):
    """A candidate confirmed (or not) against a places provider. This is what hosts store.

    Idempotency key for consumers: candidate.source.shared_url when present,
    else (provider, place_id).
    """

    candidate: PlaceCandidate
    provider: str
    place_id: str | None = None
    resolved_name: str | None = None
    address: str | None = None
    lat: float | None = None
    lng: float | None = None
    resolution_confidence: float = 0.0


class StageError(BaseModel):
    """A non-fatal per-item failure. Runs never abort on these."""

    stage: str  # "parse" | "fetch" | "extract" | "resolve"
    item: str  # identifier of the failed item (file path, batch index, place name)
    error: str


class RunStats(BaseModel):
    messages_parsed: int = 0
    candidates_extracted: int = 0
    places_resolved: int = 0
    resolution_failures: int = 0


class ExtractionResult(BaseModel):
    contract_version: str = CONTRACT_VERSION
    places: list[ResolvedPlace] = Field(default_factory=list)
    stats: RunStats = Field(default_factory=RunStats)
    errors: list[StageError] = Field(default_factory=list)


