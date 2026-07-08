import httpx
import pytest

from place_extractor.fetching.instagram_post import OEMBED_URL, InstagramPostFetcher

POST_URL = "https://www.instagram.com/p/ABC123/"


class FakeHttp:
    def __init__(self, responses=None, exc=None):
        self._responses = list(responses or [])
        self._exc = exc
        self.requests = []

    def get(self, url, params=None):
        self.requests.append({"url": url, "params": params})
        if self._exc is not None:
            raise self._exc
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _response(payload=None, status=200, text=None, url=OEMBED_URL):
    request = httpx.Request("GET", url)
    if payload is not None:
        return httpx.Response(status, json=payload, request=request)
    return httpx.Response(status, text=text or "", request=request)


def test_fetches_caption_from_oembed_title(settings):
    http = FakeHttp([_response({"title": "  Kaputa\u015f Plaj\u0131 caption  "})])

    caption, error = InstagramPostFetcher(settings, client=http).fetch(POST_URL)

    assert error is None
    assert caption == "Kaputa\u015f Plaj\u0131 caption"
    assert http.requests == [{"url": OEMBED_URL, "params": {"url": POST_URL}}]


def test_falls_back_to_public_page_description_when_oembed_has_no_title(settings):
    html = '<html><head><meta property="og:description" content="Ka\u015f Limana\u011fz\u0131 koyu"></head></html>'
    http = FakeHttp([_response({"html": "<blockquote></blockquote>"}), _response(text=html, url=POST_URL)])

    caption, error = InstagramPostFetcher(settings, client=http).fetch(POST_URL)

    assert error is None
    assert caption == "Ka\u015f Limana\u011fz\u0131 koyu"
    assert [request["url"] for request in http.requests] == [OEMBED_URL, POST_URL]


@pytest.mark.parametrize(
    "response_or_exc",
    [
        _response({"error": "deleted"}, status=404),
        _response({"error": "rate"}, status=429),
        httpx.ConnectError("network down", request=httpx.Request("GET", OEMBED_URL)),
        _response({}),
    ],
)
def test_fetch_failures_are_non_fatal_stage_errors(settings, response_or_exc):
    http = FakeHttp([response_or_exc] if not isinstance(response_or_exc, Exception) else [], response_or_exc if isinstance(response_or_exc, Exception) else None)

    caption, error = InstagramPostFetcher(settings, client=http).fetch(POST_URL)

    assert caption is None
    assert error is not None
    assert error.stage == "fetch"
    assert error.item == POST_URL
