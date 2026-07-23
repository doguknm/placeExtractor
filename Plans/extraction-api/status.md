# Status — Stateless /extract API with API-key auth, three input types, Railway deployment

**Started**: 2026-07-22
**Last updated**: 2026-07-22

## Lane Status

| Lane | Status | Reviewer | Notes |
|------|--------|----------|-------|
| database | out of scope | — | No DB in this repo; no action needed |
| backend | not started | reviewer-backend | Depends on nothing; implementable immediately |
| frontend | out of scope | — | No UI; iOS integration is a separate plan in placeSaver repo |
| tests | not started | — | Integration tests can start once create_api_app() factory exists |

## Drift Log

_Append here when any lane discovers the spec is wrong. Do not edit lane files mid-flight._

- 2026-07-22: Initial plan produced. Database and frontend lanes confirmed out of scope.

## Open Items

Carried over from brief's OPEN_QUESTIONS:

1. **Rate limiting**: Should POST /extract have a per-key rate limit (e.g. slowapi) on Railway,
   or is it deferred entirely? Recommend defer for v1 (TestFlight personal scale). Document as
   a known gap in ARCHITECTURE.md. Decision needed before GA.

2. **Proxy / rotating IP for post_url fetch**: Instagram anonymous fetch is fragile (HTTP 400
   "feedback_required", 429 throttle). Proxy support is explicitly deferred for v1; reliability
   limitation must be documented in ADR 0006 and ARCHITECTURE.md. No action in this plan.

3. **Non-Instagram URLs in post_url mode**: If `body.url` is not an `instagram.com/p|reel|tv`
   URL, `_fetch_captions()` skips caption fetching silently. The LLM receives only a message
   with `shared_url` set and no caption — likely 0 candidates. Should the API return an explicit
   StageError for non-Instagram URLs, or is silent degradation acceptable? Recommendation: add a
   validation check at the API layer and return HTTP 422 for non-Instagram URLs. Decision needed
   before implementation.

4. **city_hint in /extract/file**: The multipart form currently has `city_hint` as an optional
   form field. Confirm this is preferred over a query parameter (consistent with /ingest, which
   uses a query param). If changing to a query param, update backend.md before implementation.
