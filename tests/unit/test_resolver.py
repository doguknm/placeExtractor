from datetime import datetime, timezone

import httpx
import pytest

from place_extractor.models import NormalizedMessage, PlaceCandidate
from place_extractor.resolution.google_places import FIELD_MASK, GooglePlacesResolver


def _candidate(name="Walter's Coffee Roastery", city_hint="Kadıköy"):
    return PlaceCandidate(
        name=name,
        city_hint=city_hint,
        source=NormalizedMessage(
            conversation="c",
            sender="s",
            sent_at=datetime(2026, 6, 15, tzinfo=timezone.utc),
            shared_url="https://instagram.com/reel/ABC123/",
        ),
        confidence=0.9,
    )


class FakeHttp:
    def __init__(self, payload, status=200):
        self._payload = payload
        self._status = status
        self.last_request = None

    def post(self, url, headers=None, json=None):
        self.last_request = {"url": url, "headers": headers, "json": json}
        return httpx.Response(
            self._status, json=self._payload, request=httpx.Request("POST", url)
        )


FOUND = {
    "places": [
        {
            "id": "ChIJwalters123",
            "displayName": {"text": "Walter's Coffee Roastery"},
            "formattedAddress": "Kadıköy, İstanbul",
            "location": {"latitude": 40.99, "longitude": 29.03},
        }
    ]
}


def test_resolves_top_result(settings):
    http = FakeHttp(FOUND)
    place = GooglePlacesResolver(settings, client=http).resolve(_candidate())
    assert place.place_id == "ChIJwalters123"
    assert place.resolved_name == "Walter's Coffee Roastery"
    assert place.lat == 40.99 and place.lng == 29.03
    assert place.resolution_confidence > 0.9  # near-exact name match
    assert http.last_request["headers"]["X-Goog-FieldMask"] == FIELD_MASK
    assert http.last_request["json"]["textQuery"] == "Walter's Coffee Roastery, Kadıköy"


def test_city_hint_fallback_from_run(settings):
    http = FakeHttp(FOUND)
    GooglePlacesResolver(settings, client=http).resolve(
        _candidate(city_hint=None), city_hint="Istanbul"
    )
    assert http.last_request["json"]["textQuery"].endswith(", Istanbul")


def test_no_match_keeps_candidate_with_null_place_id(settings):
    place = GooglePlacesResolver(settings, client=FakeHttp({})).resolve(_candidate())
    assert place.place_id is None
    assert place.resolution_confidence == 0.0
    assert place.candidate.name == "Walter's Coffee Roastery"


def test_quota_error_raises_for_pipeline_to_catch(settings):
    resolver = GooglePlacesResolver(settings, client=FakeHttp({"error": "quota"}, status=429))
    with pytest.raises(httpx.HTTPStatusError):
        resolver.resolve(_candidate())
