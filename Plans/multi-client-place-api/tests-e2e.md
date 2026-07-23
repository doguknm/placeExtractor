# Tests (E2E) — Multi-client Public Place API

**Lane**: tests-e2e
**Tool**: TestSprite (E2E)
**Status**: not started
**Brief**: ./2026-07-21-summary.md

---

## Scope

End-to-end tests that drive the live service over HTTP, verifying complete request-response cycles against a running instance with real (or stubbed) downstream calls. These tests validate the user-observable contract of new and modified endpoints.

---

## TestSprite PRD Summary

**Feature name**: Multi-client Public Place API — auth, hints, and single-URL extraction.

**Primary user flows:**

1. **Authenticated file upload (POST /ingest)**: A client POSTs a valid Instagram export file with `X-API-Key`, optional `content_focus=venue`, `country_hint=Turkey`, and `state_hint=Istanbul`. The server returns `{job_id, status:"pending"}`. The client polls `GET /jobs/{id}` (same key) until `status` is `succeeded`. The job result contains `places` records.

2. **Single-URL extraction (POST /extract/url)**: A client POSTs `{url:"https://www.instagram.com/p/<valid_public_reel>/", content_focus:["venue"], city_hint:"Istanbul"}` with `X-API-Key`. The server responds synchronously with `{places:[...], errors:[...]}` containing at least one resolved place (or an empty list if the post has no place content — but not a 502).

3. **Auth rejection**: A client POSTs to POST /ingest without `X-API-Key`. The server returns HTTP 401.

4. **Domain rejection**: A client POSTs `{url:"https://youtube.com/watch?v=abc"}` to POST /extract/url with a valid key. The server returns HTTP 422 with `detail:"unsupported_platform"`.

5. **Rate limit**: A client exceeds the configured RPM on POST /extract/url (e.g., submits 70 requests in 60 s). The 61st request returns HTTP 429.

**Valid credential example**: `X-API-Key: <value of PLACE_EXTRACTOR_API_KEY_WEB>` (configured in test env).

**Invalid credential example**: `X-API-Key: not-a-real-key`.

**Expected pass/fail per flow:**
- Flow 1: PASS — `{job_id, status:"pending"}` → polling → `status:"succeeded"` with places.
- Flow 2: PASS — synchronous `{places:[...], errors:[...]}` in under 30 s.
- Flow 3: FAIL expected — HTTP 401 response.
- Flow 4: FAIL expected — HTTP 422 with `detail:"unsupported_platform"`.
- Flow 5: FAIL on request 61+ — HTTP 429 response.

---

## Test Plan by Acceptance Criterion

| AC | Lane | Tier | Description |
|---|---|---|---|
| AC2 | backend | E2E | POST /extract/url with a real public Instagram URL returns 200 with non-null `places` field and `errors` field; response arrives in under 30 s. |
| AC2 | backend | E2E | POST /extract/url does NOT create a new job in `GET /jobs` listing. |
| AC3 | backend | E2E | POST /ingest with missing `X-API-Key` header returns 401. |
| AC3 | backend | E2E | GET /jobs/{id} with missing `X-API-Key` header returns 401. |
| AC3 | backend | E2E | POST /extract/url with missing `X-API-Key` header returns 401. |
| AC3 | backend | E2E | POST /ingest with `X-API-Key: invalid-value` returns 401. |
| AC4 | backend | E2E | POST /extract/url: 60 sequential requests succeed; the 61st returns 429 (test with a low RPM limit set in test env). |
| AC6 | backend | E2E | POST /extract/url with `url:"https://youtube.com/watch?v=abc"` returns 422 with `detail:"unsupported_platform"`. |
| AC6 | backend | E2E | POST /extract/url with `url:"ftp://instagram.com/p/xyz"` returns 422 with `detail:"unsupported_platform"`. |
| AC10 | backend | E2E | POST /extract/url with a URL that reliably returns no oEmbed caption (simulate via env-configured stub or a provably private/deleted post) returns 502 with `error:"fetch_failed"`. |

---

## Test Environment Requirements

- Service running against test env: `PLACE_EXTRACTOR_API_KEY_WEB=test-key-web`, `PLACE_EXTRACTOR_API_KEY_IOS=test-key-ios`, `PLACE_EXTRACTOR_RATE_LIMIT_WEB_RPM=60` (or lower for rate-limit test).
- For the rate-limit E2E test: set `PLACE_EXTRACTOR_RATE_LIMIT_WEB_RPM=5` and submit 6 requests.
- For the 502 E2E test: either use a known-deleted Instagram URL or stub the oEmbed HTTP call at the network level.
- Real `ANTHROPIC_API_KEY` and `GOOGLE_PLACES_API_KEY` are required for flow 1 and flow 2 (or use a stub mode if the service supports it).

---

## Out of Scope

- Unit-level prompt content verification (covered in tests-other.md).
- Auth key value leakage to logs (covered in tests-other.md via log inspection).
- ContentFocus prompt injection verification (covered in tests-other.md).
- TikTok E2E tests — deferred until spike passes and `TIKTOK_ENABLED=True`.
- CORS preflight E2E (covered in tests-other.md at the header-inspection level).
