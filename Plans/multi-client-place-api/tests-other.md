# Tests (Unit / Integration) — Multi-client Public Place API

**Lane**: tests-other
**Tool**: Playwright MCP (integration / API-level); pytest for unit tests
**Status**: not started
**Brief**: ./2026-07-21-summary.md

---

## Scope

Unit tests for core library changes (`src/place_extractor/`) and integration tests for service-layer behaviour that does not require a full live service or real external APIs. External HTTP calls (oEmbed, LLM, Google Places) are mocked/stubbed at the httpx or client-class level.

---

## Test Plan by Acceptance Criterion

| AC | Lane | Tier | Tool | Description |
|---|---|---|---|---|
| AC1 | backend | integration | pytest | POST /ingest with no new params: response body identical to pre-feature baseline (serialised comparison). |
| AC1 | backend | integration | pytest | POST /ingest with `content_focus=["venue"]`, `country_hint="Turkey"`, `state_hint="Istanbul"`: job starts; params logged in job record or passed into pipeline (assert mock call args). |
| AC2 | backend | integration | pytest | POST /extract/url (mocked fetcher + LLM + resolver): returns 200 `{places:[...], errors:[...]}` shape; `places` is a list; `errors` is a list. |
| AC2 | backend | unit | pytest | `pipeline.run_url()`: builds a synthetic `NormalizedMessage` with `shared_url` set and `text=""` before fetching; verifies fetcher is called with that message. |
| AC2 | backend | unit | pytest | `pipeline.run_url()`: raises `FetchFailedError` when fetcher returns `None`; does not call extractor or resolver. |
| AC3 | backend | integration | pytest | All eight endpoints return 401 when `X-API-Key` header is absent. |
| AC3 | backend | integration | pytest | All eight endpoints return 401 when `X-API-Key` has an unrecognised value. |
| AC3 | backend | unit | pytest | `get_api_key` dependency: verifies key value is not present in any log record emitted during a 401 rejection (use log capture). |
| AC4 | backend | unit | pytest | `RateLimiter.check_and_record("web")`: N=limit succeeds; N+1 raises 429. |
| AC4 | backend | unit | pytest | `RateLimiter`: ios and web counters are independent (ios at limit does not affect web). |
| AC4 | backend | unit | pytest | `RateLimiter`: timestamps older than 60 s are evicted before the limit check (sliding window correctness). |
| AC5 | backend | integration | pytest | OPTIONS request to POST /extract/url with `Origin: https://example.com` and `PLACE_EXTRACTOR_CORS_ORIGINS=https://example.com` returns `Access-Control-Allow-Origin: https://example.com`. |
| AC5 | backend | integration | pytest | OPTIONS request with unregistered origin returns no `Access-Control-Allow-Origin` header. |
| AC5 | backend | integration | pytest | CORS middleware is not added when `PLACE_EXTRACTOR_CORS_ORIGINS` is unset (no header on any response). |
| AC6 | backend | unit | pytest | `validate_url_domain("https://youtube.com/watch?v=abc")` raises 422 `unsupported_platform`. |
| AC6 | backend | unit | pytest | `validate_url_domain("https://instagram.com/p/xyz")` returns `"instagram.com"` without raising. |
| AC6 | backend | unit | pytest | `validate_url_domain("ftp://instagram.com/p/xyz")` raises 422 `unsupported_platform`. |
| AC6 | backend | unit | pytest | Domain validation is called before any network I/O: assert oEmbed stub is not called when domain is invalid. |
| AC7 | core | unit | pytest | `ContentFocus` is importable from `place_extractor.models` without importing FastAPI. |
| AC7 | core | unit | pytest | `ContentFocus.venue` and `ContentFocus.natural_area` values are `"venue"` and `"natural_area"`. |
| AC7 | core | unit | pytest | Prompt builder with `content_focus=[ContentFocus.venue]`: assembled system prompt contains "venue" focus instruction; does not contain "natural_area" instruction. |
| AC7 | core | unit | pytest | Prompt builder with `content_focus=None`: system prompt is identical to baseline (no focus block appended). |
| AC8 | core | unit | pytest | Adding a stub `ContentFocus.recipe = "recipe"` and a `_FOCUS_LABELS["recipe"]` entry: prompt builder includes it without any other code change; no structural test failure. |
| AC9 | core | unit | pytest | `pipeline.run()` called with `country_hint="France"`, `state_hint="Île-de-France"`: mock resolver receives `country_hint` and `state_hint` kwargs; mock prompt builder receives same values. |
| AC9 | core | unit | pytest | `pipeline.run_url()` called with `country_hint="France"`: mock resolver and prompt builder both receive `country_hint`. |
| AC10 | backend | integration | pytest | POST /extract/url (stubbed fetcher returning `None`) → HTTP 502 with body `{"error":"fetch_failed","detail":"<non-empty string>"}`. |
| AC10 | backend | integration | pytest | POST /extract/url (stubbed fetcher returning `None`) → does NOT return HTTP 200. |
| AC11 | — | manual | — | TikTok spike: run `curl "https://www.tiktok.com/oembed?url=<real_url>"` and record the response fields in ADR 0006. Automated test is not possible until the spike outcome is known. |
| AC12 | — | unit | pytest | `docs/adr/0006-bare-url-ingestion.md` exists and contains the required section headings (scope, platforms, ToS review note, SSRF mitigations, spike outcome, rate-limit risk). |
| AC13 | — | unit | pytest | `CHANGELOG.md` contains an entry mentioning "POST /extract/url" under `## [Unreleased]`. |
| AC13 | — | unit | pytest | `README.md` contains all five new env var names (`PLACE_EXTRACTOR_API_KEY_IOS`, `PLACE_EXTRACTOR_API_KEY_WEB`, `PLACE_EXTRACTOR_RATE_LIMIT_IOS_RPM`, `PLACE_EXTRACTOR_RATE_LIMIT_WEB_RPM`, `PLACE_EXTRACTOR_CORS_ORIGINS`). |

---

## Additional Unit Tests (Inherited Gotchas)

These guard against regressions in the existing recurring problems that the new code paths touch:

| Area | Description |
|---|---|
| Thinking blocks (Recurring Problem 1) | `AnthropicClient.complete()` test: mock response with a leading `ThinkingBlock` + a `TextBlock`; assert only the text block content is returned and no `AttributeError` is raised. This test already exists; verify it covers the `run_url()` extraction path. |
| `review_drafts` soft-delete (Recurring Problem 3) | Confirm POST /extract/url router does not query `review_drafts` at all (assert no SQLite call in the URL extraction path). |

---

## Test Fixtures Required

- `fake_oembed_caption: str` — a realistic Instagram oEmbed JSON response body containing a caption with place names.
- `fake_place_candidate: PlaceCandidate` — for mocking extractor output.
- `fake_resolved_place: ResolvedPlace` — for mocking resolver output.
- `test_api_key_web: str = "test-key-web"` — stable test value; set in `PLACE_EXTRACTOR_API_KEY_WEB` for integration tests.
- `test_api_key_ios: str = "test-key-ios"` — stable test value.
- `app_with_low_rate_limit` — a FastAPI `TestClient` fixture with `PLACE_EXTRACTOR_RATE_LIMIT_WEB_RPM=5`.

---

## Out of Scope

- Full E2E with real oEmbed network calls (covered in tests-e2e.md).
- TikTok-specific tests (deferred until spike passes).
- Performance/load testing.
- Auth key rotation (out of scope for this feature).
