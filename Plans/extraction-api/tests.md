# Tests — Stateless /extract API with API-key auth, three input types, Railway deployment

**Lane**: tests
**Tools**: Playwright MCP (unit / integration), TestSprite MCP (E2E)
**Status**: not started
**Brief**: ./2026-07-22-summary.md

---

## Test Plan by Acceptance Criterion

| AC | Lane | Tier | Tool | Description |
|----|------|------|------|-------------|
| AC1 | backend | integration | Playwright MCP | POST /extract/file with valid key + small .html export returns 200 ExtractionResult; assert no DB file is written |
| AC1 | backend | integration | Playwright MCP | POST /extract/file with valid key + .zip export returns 200 ExtractionResult |
| AC2 | backend | integration | Playwright MCP | POST /extract raw_text returns 200; assert stats.messages_parsed == 1 |
| AC2 | backend | unit | Playwright MCP | pipeline.run_messages() called with one synthetic NormalizedMessage returns ExtractionResult with messages_parsed == 1 |
| AC3 | backend | integration | Playwright MCP | POST /extract post_url where InstagramPostFetcher is mocked to raise — response is 200, errors contains stage=="fetch" entry, places == [] |
| AC3 | backend | integration | Playwright MCP | POST /extract post_url with a real (but possibly unavailable) URL returns 200 regardless of fetch outcome |
| AC4 | backend | integration | Playwright MCP | POST /extract/file with missing X-Api-Key header returns 401 |
| AC4 | backend | integration | Playwright MCP | POST /extract with wrong X-Api-Key value returns 401 |
| AC4 | backend | integration | Playwright MCP | POST /extract with empty X-Api-Key header returns 401 |
| AC5 | backend | integration | Playwright MCP | POST /extract raw_text where extractor returns 0 candidates — response body contains "errors" key (may be []) |
| AC5 | backend | unit | Playwright MCP | Serialize ExtractionResult with empty places and empty errors — "errors" key is present in JSON output |
| AC6 | backend | integration | Playwright MCP | POST /extract/file with a file > api_max_upload_mb returns 413 |
| AC7 | backend | E2E | TestSprite | GET https://<railway-url>/docs returns 200 after Railway deploy |
| AC7 | backend | E2E | TestSprite | POST /extract/file to Railway URL with valid key + small export returns 200 with ExtractionResult |
| AC8 | backend | unit | Playwright MCP | docs/adr/0006-caller-supplied-post-url.md exists and contains expected section headings |
| AC9 | backend | unit | Playwright MCP | PLACE_EXTRACTOR_API_KEYS value does not appear in any response body for requests to the api app |
| AC10 | backend | integration | Playwright MCP | POST /ingest, GET /jobs/test-id, GET /rules all return expected codes from review service — unmodified |

---

## Detailed Test Notes

### pipeline.run_messages() unit tests (AC2, AC5)

These tests live in `tests/` and import only from `place_extractor.*`. No FastAPI dependency.

- **Happy path**: build one `NormalizedMessage(conversation="api", sender="api", sent_at=utcnow(), text="great sushi at Sushi Kazan in Karaköy")`, call `run_messages([msg])` with a stubbed extractor and resolver, assert `result.stats.messages_parsed == 1` and `result.errors == []`.
- **Fetch failure**: build a `NormalizedMessage(shared_url="https://www.instagram.com/p/abc/")`, stub `InstagramPostFetcher.fetch` to return `(None, StageError(stage="fetch", item=url, error="timeout"))`, call `run_messages([msg])`, assert `len(result.errors) == 1` and `result.errors[0].stage == "fetch"`.
- **run() delegation**: call `pipeline.run(some_export_path)` with a patched `run_messages`; assert `run_messages` was called once with `messages_parsed` equal to the count returned by the parser.

### API integration tests (AC1–AC6, AC10)

Use `httpx.TestClient` (or `starlette.testclient.TestClient`) against `create_api_app()` with a test `ApiSettings` (one known key). Do not start a real server. Do not use the Railway URL.

Key fixture pattern:
```python
@pytest.fixture
def client():
    settings = ApiSettings(place_extractor_api_keys="test-key-abc", api_max_upload_mb=1)
    return TestClient(create_api_app(api_settings=settings))

VALID_HEADERS = {"X-Api-Key": "test-key-abc"}
```

For file-upload tests, use the smallest possible fixture export (a few messages of HTML or JSON).
For LLM calls in integration tests, stub `LLMExtractor.extract` to return `([], [])` to avoid
live Anthropic API calls. For resolver calls, stub `GooglePlacesResolver.resolve` similarly.

File size limit test: write a 2-byte file; set `api_max_upload_mb=0.000001` in the test settings
(or write a file just over 1 MB) and assert 413.

Review service non-regression (AC10): import `create_app` from `service.app.main`, create a
`TestClient` against it, and run the existing review service tests unchanged.

### E2E tests (AC7) — TestSprite

These run against the live Railway deployment. They require `RAILWAY_API_URL` and
`PLACE_EXTRACTOR_API_KEY` env vars set in the CI environment (or TestSprite config).

Scenarios:
1. Health check: `GET <RAILWAY_API_URL>/docs` → 200.
2. Smoke extract: `POST <RAILWAY_API_URL>/extract` with `{"type":"raw_text","text":"Karaköy Lokantası in Karaköy Istanbul"}`, header `X-Api-Key: <key>` → 200, response contains `"places"`, `"stats"`, `"errors"` keys.
3. Smoke auth: same request without `X-Api-Key` → 401.

TestSprite should NOT run LLM-heavy assertions on response content (places may be empty if
keys are not funded); only assert HTTP status codes and response shape (key presence).

---

## TestSprite PRD Summary

**Feature name**: placeExtractor stateless extraction API

**Primary user flow**: An iOS app (TestFlight) calls `POST /extract` with a JSON body
containing either a raw place mention text (`type=raw_text`) or an Instagram post URL
(`type=post_url`). The API returns an `ExtractionResult` JSON object with `places`, `stats`,
and `errors` fields. The caller reads `places` to store resolved POI records; if `places` is
empty, the caller inspects `errors` for diagnostic `StageError` objects.

**Valid credential example**: Request header `X-Api-Key: test-key-abc` (matches a key in
`PLACE_EXTRACTOR_API_KEYS`). Response HTTP 200 with body
`{"contract_version":"1","places":[],"stats":{...},"errors":[]}`.

**Invalid credential example**: Request header `X-Api-Key: wrong-key` or header absent.
Response HTTP 401 with body `{"detail":"Unauthorized"}`.

**Expected pass behavior**: HTTP 200; body is valid JSON; top-level keys `places`, `stats`,
`errors` are all present; `errors` is a list (may be empty).

**Expected fail behavior for fetch failure**: HTTP 200 (not 500); `places` is `[]`; `errors`
contains at least one object with `"stage": "fetch"`; `stats.messages_parsed` is 1.

**Expected fail behavior for bad auth**: HTTP 401; body contains `{"detail":"Unauthorized"}`.

---

## Out of Scope

- Browser UI tests (no frontend lane for this feature).
- Load / stress testing (personal scale; deferred).
- Private Instagram post scenarios (fetch will fail with a StageError; that is tested via the
  generic fetch-failure path above).
- Testing proxy or rotating-IP behavior (out of scope for v1).
- End-to-end LLM quality assertions (non-deterministic; covered by manual smoke test only).
