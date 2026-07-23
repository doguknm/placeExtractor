# Feature Plan: multi-client-place-api

**Date:** 2026-07-21
**Status:** planned

## Summary

Extend the placeExtractor FastAPI service into a publicly reachable, multi-client API: add API-key auth and per-client rate limiting to every endpoint, add optional content-type and geographic hint parameters to `POST /ingest`, and introduce a new synchronous `POST /extract/url` endpoint that accepts a single public Instagram or TikTok post URL and returns resolved places directly, with no review workflow.

## Problem

The service today is documented as a "single-user local dev/test tool" with **no authentication at all**, an async job-and-poll contract, and file-export-only ingestion. The user wants to call it from an iPhone app and a separate website they will build. That requires three things the system does not have: an auth/security model spanning untrusted client types, a synchronous single-URL ingestion path, and parametric hints (content type, country/state) to steer extraction and resolution.

Two documented constraints stand directly in the way. ADR 0005 permits unauthenticated caption fetching **only** for a `shared_url` found inside the user's own export, and explicitly forbids fetching anything else — a bare API-submitted URL is precisely the forbidden case. TikTok is not covered by any ADR.

## Architecture decisions

- **New ADR 0006 (`docs/adr/0006-bare-url-ingestion.md`) gates the entire URL path.** It authorises bare public post URLs via anonymous tokenless oEmbed for Instagram and TikTok, and must be written and accepted before any URL-fetch code merges. ADR 0001's scraping/Graph-API/yt-dlp prohibition is unchanged.
- **TikTok is gated behind a verification spike.** TikTok's oEmbed caption coverage is unverified and its ToS language on "automated scripts collecting information" needs a documented review. `TIKTOK_ENABLED` defaults to `False`; a failed spike means TikTok URLs return 422 `tiktok_not_yet_supported`.
- **Two distinct endpoints, not one endpoint with a mode flag.** `POST /ingest` stays async/job-based; `POST /extract/url` is fully synchronous. This keeps the latency contract unambiguous for a mobile caller and keeps single-URL extractions out of the job/review tables.
- **Auth is scoped API keys held in env**, not OAuth/PKCE and not SQLite. Two keys (`PLACE_EXTRACTOR_API_KEY_IOS`, `PLACE_EXTRACTOR_API_KEY_WEB`) resolve to a client name via a FastAPI dependency; only the name propagates downstream. Keeping keys out of SQLite sidesteps the ADR 0003 addendum's "review-tooling data only" scope entirely.
- **No schema change.** Rate-limit counters are an in-memory sliding window (`collections.deque`, no slowapi); the oEmbed response cache is an in-memory dict (300 s TTL, 256 entries, caption only so different hints still re-run the LLM). Both reset on restart — accepted and documented.
- **`ContentFocus` is a StrEnum in core `models.py`**, not in `service/`, so `LLMExtractor` can use it without importing FastAPI. It steers the prompt only — no output filtering, nothing dropped. New values (`recipe`, `product_device`) are added by appending to the enum plus one `_FOCUS_LABELS` entry.
- **`pipeline.run_url()` sits alongside `run()`** in core, building a synthetic `NormalizedMessage` from the fetched caption and feeding the existing fetch→extract→resolve chain. It raises `FetchFailedError`, which the service maps to HTTP 502 — the single-URL path has no fallback text, so a fetch failure must not degrade to a 200 with an empty list.
- **SSRF mitigation:** a domain allowlist validated before any network I/O, scheme restricted to http(s), redirects capped.

## Planned file changes

Core (`src/place_extractor/`, must stay FastAPI-free):
- `models.py` — add `ContentFocus` StrEnum
- `exceptions.py` (new) — `FetchFailedError`
- `extraction/prompts.py` — `content_focus` + `country_hint`/`state_hint` params, `_FOCUS_LABELS` map
- `pipeline.py` — extend `run()` with `country_hint`/`state_hint`/`content_focus`; add `run_url()`
- `fetching/` — extend the Instagram fetcher into a multi-platform oEmbed fetcher (post-spike)

Service (`service/`):
- `app/auth.py` (new) — `get_api_key` dependency
- `app/rate_limiter.py` (new) — sliding-window `RateLimiter`
- `app/url_cache.py` (new) — short-TTL oEmbed caption cache
- `app/constants.py` — `TIKTOK_ENABLED` flag
- `app/main.py` — CORS middleware
- `app/routers/extract_url.py` (new) — `POST /extract/url`
- every existing router — inject `Depends(get_api_key)` + rate-limiter call
- `static/` — add `X-API-Key` to the SPA's fetch calls (inline dev fix)

Docs: `docs/adr/0006-bare-url-ingestion.md` (new), `CHANGELOG.md`, `README.md`, `ARCHITECTURE.md`.

No database migration.

## Open questions

1. **Rate-limit persistence** — counters reset on restart. Accepted as a known limitation; if persistence is ever needed, an ADR 0003 amendment is required first, since rate-limit counters do not qualify as "review-tooling data."
2. **Key rotation** — keys live in env, so rotation requires a service restart. Adding `last_used_at`/`is_active` columns would also need an ADR 0003 amendment.
3. **TikTok ToS** — whether the official `tiktok.com/oembed` endpoint is exempt from TikTok's prohibition on automated collection is unconfirmed; ADR 0006 must record the ToS URL and conclusion.
4. **Deterministic rules on the URL path** — current recommendation excludes rules post-processing from `run_url()`; needs user confirmation before implementation.
5. **`PlaceResolver` hint threading** — unverified whether `city_hint` currently reaches the Google Places call or is prompt-only. If prompt-only, closing that gap is in scope.
6. **Tokenless oEmbed rate limits** — Meta's tokenless route carries lower limits than the token-based route; the in-memory URL cache mitigates duplicate fetches but the ceiling is untested under multi-client load.
