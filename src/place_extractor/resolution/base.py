from typing import Protocol

from ..models import PlaceCandidate, ResolvedPlace


class PlaceResolver(Protocol):
    """Extension point: Google Places today; OSM/Foursquare can implement the
    same protocol later (ADR 0004)."""

    provider: str

    def resolve(self, candidate: PlaceCandidate, city_hint: str | None = None) -> ResolvedPlace:
        """Confirm a candidate against a POI provider.

        No-match returns a ResolvedPlace with place_id=None (kept for host-side
        review). Transport/quota errors may raise; the pipeline catches them.
        """
        ...
