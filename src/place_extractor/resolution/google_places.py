from difflib import SequenceMatcher

import httpx

from ..config import Settings
from ..models import PlaceCandidate, ResolvedPlace

SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
FIELD_MASK = "places.id,places.displayName,places.formattedAddress,places.location"


class GooglePlacesResolver:
    provider = "google_places"

    def __init__(self, settings: Settings, client: httpx.Client | None = None):
        self._settings = settings
        self._client = client or httpx.Client(timeout=10.0)

    def resolve(self, candidate: PlaceCandidate, city_hint: str | None = None) -> ResolvedPlace:
        city = candidate.city_hint or city_hint
        query = f"{candidate.name}, {city}" if city else candidate.name
        response = self._client.post(
            SEARCH_URL,
            headers={
                "X-Goog-Api-Key": self._settings.google_places_api_key or "",
                "X-Goog-FieldMask": FIELD_MASK,
            },
            json={
                "textQuery": query,
                "languageCode": self._settings.places_language,
                "regionCode": self._settings.places_region,
            },
        )
        response.raise_for_status()
        places = response.json().get("places", [])
        if not places:
            return ResolvedPlace(candidate=candidate, provider=self.provider)
        top = places[0]
        resolved_name = (top.get("displayName") or {}).get("text")
        location = top.get("location") or {}
        similarity = SequenceMatcher(
            None, candidate.name.lower(), (resolved_name or "").lower()
        ).ratio()
        return ResolvedPlace(
            candidate=candidate,
            provider=self.provider,
            place_id=top.get("id"),
            resolved_name=resolved_name,
            address=top.get("formattedAddress"),
            lat=location.get("latitude"),
            lng=location.get("longitude"),
            resolution_confidence=round(similarity, 3),
        )
