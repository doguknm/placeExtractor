# Backend — Multi-client Public Place API

**Lane**: backend
**Tool**: Codex CLI
**Status**: not started
**Brief**: ./2026-07-21-summary.md
**Depends on**: ./database.md (no schema changes needed — proceed immediately)

---

## Goal

Extend the FastAPI service to be callable by multiple external clients (iOS app, website) over the public internet: add API-key auth and per-client rate limiting to every endpoint, add three optional hint parameters to POST /ingest, and introduce a new synchronous POST /extract/url endpoint that accepts a single public Instagram or TikTok post URL and returns places directly without a review workflow.

---

## Critical Sequencing Constraints

These two gates block specific bodies of work and must be resolved in order:

1. **ADR 0006 must be authored and accepted before any bare-URL fetching code merges.** ADR 0005 explicitly forbids fetching content not reachable from a `shared_url` in the user's own export. A bare API-submitted URL is exactly that case. ADR 0006 supersedes ADR 0005 for this narrow scope. Write ADR 0006 first; all URL-ingestion code is blocked until it is accepted.

2. **TikTok oEmbed verification spike must be completed before any TikTok-specific code ships.** The spike: call `https://www.tiktok.com/oembed?url=<real_public_tiktok_url>` manually or via a throwaway script; confirm the response body contains a `title` or `description` field with place-useful text; review the response fields against what Instagram's oEmbed returns. Document the outcome in ADR 0006. If the spike finds no caption text, all TikTok URLs return 422 with `tiktok_not_yet_supported` and TikTok implementation is deferred. The spike result also informs the ToS review note required in ADR 0006 (TikTok's ToS language on "automated scripts collecting information" must be checked against whether the official oEmbed endpoint is excluded).

---

## Implementation Order

Work proceeds in this order. Steps 1–2 can be done in parallel; steps 3–6 depend on step 1; steps 7–11 depend on steps 3–6; step 12 is last.

```
1. ADR 0006          → acceptance gates all URL-fetch code
2. TikTok spike      → outcome gates TikTok-specific routing
3. ContentFocus StrEnum  (core: src/place_extractor/models.py)
4. Prompt builder extension  (core: extraction/prompts.py)
5. pipeline.run() signature extension  (core: pipeline.py)
6. pipeline.run_url() new function  (core: pipeline.py)
7. Auth dependency  (service: service/app/auth.py)
8. CORS middleware  (service: service/app/main.py)
9. In-memory rate limiter  (service: service/app/rate_limiter.py)
10. POST /ingest param additions  (service: service/app/routers/ingest.py)
11. POST /extract/url endpoint  (service: service/app/routers/extract_url.py)
12. Documentation  (ADR 0006 finalized, CHANGELOG, README, ARCHITECTURE)
```

---

## Endpoints

All endpoints gain `X-API-Key` header auth. Existing request/response bodies are unchanged except where noted with **bold**.

| Method | Path | Auth | Request shape | Response shape | Status codes |
|---|---|---|---|---|---|
| POST | /ingest | X-API-Key | form: `export_file`, `city_hint?:str`, **`content_focus?:list[ContentFocus]`**, **`country_hint?:str`**, **`state_hint?:str`** | `{job_id:str, status:"pending"}` | 200, 401, 422, 429 |
| GET | /jobs/{id} | X-API-Key | — | `{job_id, status, result?:ExtractionResult}` | 200, 401, 404, 429 |
| PATCH | /jobs/{id}/review/{draft_id}/included | X-API-Key | `{included:bool}` | (existing) | 200, 401, 404, 429 |
| DELETE | /jobs/{id}/review/{draft_id} | X-API-Key | — | 204 | 204, 401, 404, 429 |
| POST | /jobs/{id}/review/bulk-delete | X-API-Key | `{draft_ids:list[str]}` | (existing) | 200, 401, 404, 429 |
| POST | /jobs/{id}/approve | X-API-Key | — | `ExtractionResult` JSON | 200, 401, 404, 429 |
| POST | /rules/suggest | X-API-Key | (existing) | (existing) | 200, 401, 429 |
| **POST** | **/extract/url** | X-API-Key | `{url:str, content_focus?:list[ContentFocus], country_hint?:str, state_hint?:str, city_hint?:str}` | `{places:list[ResolvedPlace], errors:list[StageError]}` | 200, 401, 422, 429, 502 |

**POST /extract/url error responses (non-200):**
- 401 — missing or unrecognised `X-API-Key`
- 422 with `{"detail": "unsupported_platform"}` — URL domain not in allowlist
- 422 with `{"detail": "tiktok_not_yet_supported"}` — TikTok spike not yet passed (or failed)
- 429 — rate limit exceeded
- 502 with `{"error": "fetch_failed", "detail": "<human-readable reason>"}` — oEmbed returned no caption text (including the ~5% transient failure rate for Instagram)

---

## Business Logic

### 1. ADR 0006 (`docs/adr/0006-bare-url-ingestion.md`)

Author the ADR to cover:
- Scope of permission: bare public post URLs submitted via the API, using anonymous tokenless oEmbed only (same HTTP mechanism as ADR 0005's `shared_url` fetch).
- Both Instagram and TikTok platforms.
- SSRF mitigations: domain allowlist enforced before any network call; `httpx` follow-redirects capped to 3; no private-IP targets.
- Rate-limit risk from tokenless oEmbed: Meta's tokenless oEmbed carries lower limits than the token-based route; a per-URL in-memory response cache (TTL 300 s, max 256 entries) is applied in the service layer to reduce duplicate calls when two clients submit the same URL.
- TikTok ToS review note: confirm whether the official `tiktok.com/oembed` endpoint is exempted from TikTok's prohibition on "automated scripts collecting information." Document the ToS URL and conclusion.
- TikTok spike outcome: results of the manual verification spike (response fields, caption coverage). If spike fails, record the deferral decision.
- Rollback: if oEmbed rate limits prove problematic post-launch, the URL-ingestion path can be disabled by setting `PLACE_EXTRACTOR_URL_INGESTION_ENABLED=0` (a single feature flag checked in the router before any fetch).

### 2. ContentFocus StrEnum

Location: `src/place_extractor/models.py` (no FastAPI import; core-safe).

```python
# pseudocode
class ContentFocus(str, Enum):
    venue = "venue"
    natural_area = "natural_area"
```

Rules:
- New values are added by appending to the enum only — no structural change to request models, pipeline signature, or prompt builder.
- Must remain in `src/place_extractor/models.py` so `LLMExtractor` can use it without importing FastAPI.

### 3. Prompt Builder Extension (`extraction/prompts.py`)

Add optional `content_focus: list[ContentFocus] | None = None` parameter to the function that assembles the LLM system prompt.

When `content_focus` is provided and non-empty, append a focused instruction block after the existing system prompt. Example block:

```
Focus your extraction on the following content type(s): {label_list}.
Prioritise identifying {expanded_description} when mentioned.
This is a hint to guide priority, not a filter — do not omit any place mentioned in the content.
```

Label expansion is driven by a `_FOCUS_LABELS: dict[ContentFocus, str]` mapping in `prompts.py`. Adding a new `ContentFocus` value requires only adding one entry to `_FOCUS_LABELS`.

Geographic context block: if `country_hint` or `state_hint` are passed alongside the existing `city_hint`, extend the geographic context sentence already present in the system prompt (e.g., "The user is in {city}, {state}, {country}"). Nil values are omitted.

Fetched captions (untrusted) remain delimited in `<messages>` tags exactly as export message text is today — no change to the delimiters, only to what the system prompt around them says.

### 4. `pipeline.run()` Signature Extension

New keyword arguments added at the end (all default to `None` → backward-compatible):

```python
# pseudocode — new parameters only
def run(
    ...,  # existing positional and keyword args unchanged
    country_hint: str | None = None,
    state_hint: str | None = None,
    content_focus: list[ContentFocus] | None = None,
) -> ExtractionResult:
```

Thread `country_hint` and `state_hint`:
- To the `PlaceResolver` call (alongside existing `city_hint`) so Google Places search can be biased geographically. The resolver interface may need updating if it does not yet accept these params.
- To the prompt builder (geographic context block as described above).

Thread `content_focus` to the prompt builder.

### 5. `pipeline.run_url()` New Function

Location: `src/place_extractor/pipeline.py`, alongside `run()`.

```python
# pseudocode
def run_url(
    url: str,
    settings: Settings,
    extractor: LLMExtractor,
    resolver: PlaceResolver,
    post_fetcher: PostFetcher,
    city_hint: str | None = None,
    country_hint: str | None = None,
    state_hint: str | None = None,
    content_focus: list[ContentFocus] | None = None,
) -> ExtractionResult:
    msg = NormalizedMessage(shared_url=url, text="", conversation="api", sender=None, sent_at=None)
    caption = post_fetcher.fetch(msg)  # returns str | None
    if not caption:
        raise FetchFailedError(f"oEmbed returned no caption for {url}")
    msg.text = caption  # caption is untrusted; prompt builder will delimit it in <messages> tags
    candidates = extractor.extract([msg], content_focus=content_focus, ...)
    resolved = resolver.resolve(candidates, city_hint=city_hint, country_hint=country_hint, state_hint=state_hint)
    return ExtractionResult(places=resolved.places, errors=candidates.errors + resolved.errors)
```

`FetchFailedError` is a custom exception defined in `src/place_extractor/exceptions.py` (no FastAPI import). The service layer catches it and returns HTTP 502.

`run_url()` does NOT:
- Write to the job table
- Create `ReviewDraft` records
- Apply deterministic rules (those are for batch exports; single-URL mode returns raw resolved output)

TODO: Decide whether post-processing rules should apply to the URL path. If so, the `rules` parameter must be threaded in. Current recommendation: exclude rules from the URL path (simpler, consistent with "no review workflow" for this mode).

### 6. TikTok Platform Routing

If the TikTok spike passes: add TikTok oEmbed support either by:
- Option A: extend the existing `InstagramPostFetcher` into a multi-platform `OEmbedPostFetcher` that dispatches on the URL domain.
- Option B: create a separate `TikTokPostFetcher` implementing `PostFetcher`, and select the right fetcher in the service layer based on URL domain.

Option A is recommended (less duplication; oEmbed is structurally identical across platforms). Document the decision in a TODO comment until the spike result is known.

The oEmbed endpoint for TikTok is `https://www.tiktok.com/oembed?url={encoded_url}`. Use the same `httpx` retry pattern (≤3 retries, exponential backoff) as the existing Instagram fetcher.

A `TIKTOK_ENABLED` boolean constant in `service/app/constants.py` gates TikTok routing. Default: `False`. Set to `True` only after the spike is documented and ADR 0006 is accepted.

### 7. API Key Auth (`service/app/auth.py`)

At service startup, build a `_KEY_MAP: dict[str, str]` (key value → client name) from env:

```python
# pseudocode
_KEY_MAP = {}
if (k := os.environ.get("PLACE_EXTRACTOR_API_KEY_IOS")):
    _KEY_MAP[k] = "ios"
if (k := os.environ.get("PLACE_EXTRACTOR_API_KEY_WEB")):
    _KEY_MAP[k] = "web"
if not _KEY_MAP:
    logger.warning("No API keys configured — all requests will return 401")
```

FastAPI dependency:

```python
# pseudocode
async def get_api_key(x_api_key: str = Header(alias="X-API-Key")) -> str:
    client = _KEY_MAP.get(x_api_key)
    if client is None:
        raise HTTPException(status_code=401, detail="invalid_api_key")
    return client  # returns "ios" or "web"
```

Rules:
- The raw key value `x_api_key` is never logged, never included in error response bodies, never passed to downstream functions. Only `client` (the name) is propagated.
- Inject `Depends(get_api_key)` into every router function (existing and new).
- The `get_api_key` dependency also feeds the rate limiter (client name is the rate-limit key).

### 8. CORS Middleware (`service/app/main.py`)

```python
# pseudocode
origins = [o.strip() for o in os.environ.get("PLACE_EXTRACTOR_CORS_ORIGINS", "").split(",") if o.strip()]
if origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-API-Key"],
    )
```

If `PLACE_EXTRACTOR_CORS_ORIGINS` is unset or empty, CORS middleware is not added (iOS is unaffected; browser tests against localhost will need the var set locally).

### 9. In-Memory Rate Limiter (`service/app/rate_limiter.py`)

Sliding window implementation using `collections.deque`. No external dependencies (no slowapi).

```python
# pseudocode
class RateLimiter:
    def __init__(self):
        self._limits: dict[str, int] = {
            "ios": int(os.environ.get("PLACE_EXTRACTOR_RATE_LIMIT_IOS_RPM", 60)),
            "web": int(os.environ.get("PLACE_EXTRACTOR_RATE_LIMIT_WEB_RPM", 60)),
        }
        self._windows: dict[str, deque] = defaultdict(deque)

    def check_and_record(self, client: str) -> None:
        now = time.monotonic()
        window = self._windows[client]
        cutoff = now - 60.0
        while window and window[0] < cutoff:
            window.popleft()
        if len(window) >= self._limits.get(client, 60):
            raise HTTPException(status_code=429, detail="rate_limit_exceeded")
        window.append(now)
```

Known limitation: counters reset on service restart. This is acceptable for per-minute limits and is documented in ARCHITECTURE.md.

### 10. URL Validation and Domain Allowlist

Performed in the service layer (POST /extract/url router), before calling `pipeline.run_url()`.

```python
# pseudocode
ALLOWED_DOMAINS = {"instagram.com", "www.instagram.com", "tiktok.com", "www.tiktok.com"}

def validate_url_domain(url: str) -> str:
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            raise ValueError
        if parsed.netloc not in ALLOWED_DOMAINS:
            raise HTTPException(status_code=422, detail="unsupported_platform")
    except ValueError:
        raise HTTPException(status_code=422, detail="unsupported_platform")
    return parsed.netloc
```

If domain is `tiktok.com` or `www.tiktok.com` and `TIKTOK_ENABLED` is `False`:
```python
raise HTTPException(status_code=422, detail="tiktok_not_yet_supported")
```

### 11. Per-URL oEmbed Response Cache (`service/app/url_cache.py`)

Simple in-memory cache to reduce duplicate oEmbed calls when two clients submit the same URL.

```python
# pseudocode
class UrlCache:
    TTL = 300  # seconds
    MAX_SIZE = 256

    def get(self, url: str) -> str | None: ...
    def set(self, url: str, caption: str) -> None: ...
```

Cache is keyed by the normalized URL string. Applied in the POST /extract/url router: check cache before calling `post_fetcher`; store successful caption after fetch. Cache misses and errors proceed normally. The cache is a local singleton; no persistence.

### 12. POST /extract/url Full Flow

```
1. get_api_key dependency → resolve client name
2. rate_limiter.check_and_record(client)
3. validate_url_domain(url) → 422 if not in allowlist
4. TikTok gate check → 422 if tiktok and not enabled
5. url_cache.get(url) → use cached caption if available (skip steps 6-7)
6. pipeline.run_url(url, ...) → ExtractionResult or FetchFailedError
7. On FetchFailedError → HTTP 502 {"error": "fetch_failed", "detail": str(e)}
8. On success → url_cache.set(url, caption) [inside run_url or in router]
9. Return 200 {"places": result.places, "errors": result.errors}
```

Note on step 8: the cache stores the caption, not the full ExtractionResult, because the same URL with different hints (content_focus, geographic) should re-run the LLM step. Only the oEmbed network call is cached.

### 13. Documentation Updates (AC13)

Before closing the feature:
- `docs/adr/0006-bare-url-ingestion.md` — written and accepted (gates all URL code; see above).
- `CHANGELOG.md` — add entry under `## [Unreleased]`:
  - New: POST /extract/url synchronous single-URL extraction.
  - New: X-API-Key auth on all endpoints.
  - New: `content_focus`, `country_hint`, `state_hint` parameters on POST /ingest.
  - New: CORS support via `PLACE_EXTRACTOR_CORS_ORIGINS`.
  - New: Per-client in-memory rate limiting.
- `README.md` — add:
  - New endpoints table.
  - All new env vars with descriptions (see Schema Dependencies below).
  - Note that rate-limit counters reset on service restart.
  - Note that if no API keys are configured, all requests return 401.
- `ARCHITECTURE.md` — update:
  - System boundary diagram to show auth layer in `service/`.
  - New endpoints in the endpoints table.
  - Note that `ContentFocus` StrEnum lives in core models.
  - Note that `run_url()` exists alongside `run()` in pipeline.py.
  - Known limitation: in-memory rate-limit counters reset on restart.

---

## Schema Dependencies

No database schema changes. The following env vars are consumed by `service/` only:

| Env var | Required | Default | Purpose |
|---|---|---|---|
| `PLACE_EXTRACTOR_API_KEY_IOS` | No* | — | API key for iOS client |
| `PLACE_EXTRACTOR_API_KEY_WEB` | No* | — | API key for web client |
| `PLACE_EXTRACTOR_RATE_LIMIT_IOS_RPM` | No | 60 | Requests/min for iOS client |
| `PLACE_EXTRACTOR_RATE_LIMIT_WEB_RPM` | No | 60 | Requests/min for web client |
| `PLACE_EXTRACTOR_CORS_ORIGINS` | No | "" (disabled) | Comma-separated allowed origins for CORS |

*At least one API key must be set or all requests return 401.

Existing env vars (`ANTHROPIC_API_KEY`, `GOOGLE_PLACES_API_KEY`) are unchanged.

---

## Auth and Permissions

- Two clients: `ios` (key from `PLACE_EXTRACTOR_API_KEY_IOS`) and `web` (key from `PLACE_EXTRACTOR_API_KEY_WEB`).
- Both clients have identical access to all endpoints.
- Rate limits are configured independently per client.
- No role hierarchy; no ownership model (any valid key can access any job).
- No OAuth, no sessions, no user identity.
- Key values never appear in logs, error bodies, or response headers.

---

## Core Changes Summary

These changes live in `src/place_extractor/` (no FastAPI imports):

| File | Change |
|---|---|
| `models.py` | Add `ContentFocus` StrEnum |
| `extraction/prompts.py` | Add `content_focus` and `country_hint`/`state_hint` params to prompt builder |
| `pipeline.py` | Extend `run()` with `country_hint`, `state_hint`, `content_focus`; add `run_url()` |
| `exceptions.py` (new) | Define `FetchFailedError` |
| `fetching/` (existing or new) | Extend or add fetcher to handle TikTok oEmbed (post-spike) |

These changes live in `service/` only:

| File | Change |
|---|---|
| `app/auth.py` (new) | `get_api_key` FastAPI dependency |
| `app/rate_limiter.py` (new) | `RateLimiter` class |
| `app/url_cache.py` (new) | `UrlCache` class |
| `app/constants.py` (new or existing) | `TIKTOK_ENABLED` flag |
| `app/main.py` | Add CORS middleware |
| `app/routers/extract_url.py` (new) | POST /extract/url router |
| Every existing router | Inject `Depends(get_api_key)` and rate-limiter call |

---

## Acceptance Criteria

- AC1: POST /ingest accepts `content_focus` (list[ContentFocus] | None), `country_hint` (str | None), `state_hint` (str | None). Calling POST /ingest with none of these set produces byte-for-byte identical output to before.
- AC2: POST /extract/url accepts `url`, optional `content_focus`, `country_hint`, `state_hint`, `city_hint` and returns `{places:[...], errors:[...]}` synchronously (no job_id, no polling). No ReviewDraft records are created.
- AC3: Every endpoint returns 401 for a missing `X-API-Key` header and 401 for an unrecognised key value. Key values never appear in logs or error responses.
- AC4: Per-client per-minute rate limiting: configured via env, defaults 60 RPM each. Exceeding returns 429.
- AC5: CORS headers are present on responses for origins listed in `PLACE_EXTRACTOR_CORS_ORIGINS`. Absent or empty var → no CORS headers (no regression on existing SPA, which is served same-origin).
- AC6: POST /extract/url returns 422 `unsupported_platform` for any URL whose domain is not in `{instagram.com, www.instagram.com, tiktok.com, www.tiktok.com}`. Validation happens before any network request.
- AC7: `ContentFocus` is a StrEnum in `src/place_extractor/models.py` with values `venue` and `natural_area`. When provided, the LLM system prompt includes a focused extraction instruction block. No places are dropped.
- AC8: Adding a new `ContentFocus` value (e.g. `recipe`) requires only: (a) appending to the enum and (b) adding one entry to `_FOCUS_LABELS` in `prompts.py`. No structural change to request models, pipeline signature, or prompt-builder call sites.
- AC9: `country_hint` and `state_hint` are passed through `pipeline.run()` and `pipeline.run_url()` to both the prompt builder's geographic context block and the `PlaceResolver` call.
- AC10: POST /extract/url returns HTTP 502 `{"error": "fetch_failed", "detail": "..."}` when the oEmbed fetch returns no caption text. It never returns HTTP 200 with an empty places list for a fetch failure.
- AC11: TikTok spike documented in ADR 0006. If spike passes: TikTok enabled. If spike fails: TikTok URLs return 422 `tiktok_not_yet_supported`.
- AC12: `docs/adr/0006-bare-url-ingestion.md` exists, covers all required items (scope, platforms, ToS note, SSRF mitigations, spike outcome, rate-limit risk), and is accepted before any URL-fetch code merges.
- AC13: `CHANGELOG.md`, `README.md`, and `ARCHITECTURE.md` are updated before the feature is closed.

---

## Out of Scope

- OAuth 2.0, PKCE, user registration, login, sessions, user identity.
- API key storage in SQLite (keys stay in env; rotation requires restart).
- Rate-limit counter persistence across restarts.
- Private post content.
- Output filtering based on ContentFocus (prompt steer only).
- WebSocket / push / webhook delivery.
- Graph API, yt-dlp, authenticated fetching.
- Deterministic rules post-processing in the `run_url()` path.
- Review/approve workflow for the URL path.
- TikTok support if the oEmbed spike fails.
