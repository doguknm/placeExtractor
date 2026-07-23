# Backend — Stateless /extract API with API-key auth, three input types, Railway deployment

**Lane**: backend
**Tool**: Codex CLI
**Status**: not started
**Brief**: ./2026-07-22-summary.md
**Depends on**: ./database.md (confirmed out of scope — no DB dependency; backend is implementable immediately)

## Goal

Add a stateless POST /extract surface (two URL paths, three logical input modes) to the service
layer, guarded by API-key auth, and deploy it to Railway. All three input modes return the
existing `ExtractionResult` contract (places + stats + errors) synchronously. The existing review
service and its SQLite DB are untouched.

---

## Endpoints

| Method | Path | Auth | Request shape | Response shape | Status codes |
|--------|------|------|---------------|----------------|--------------|
| POST | `/extract/file` | X-Api-Key | `multipart/form-data`: `file: UploadFile` (required), `city_hint: str` (optional form field) | `ExtractionResult` JSON | 200, 401, 413, 422 |
| POST | `/extract` | X-Api-Key | JSON body with `"type"` discriminator — see shapes below | `ExtractionResult` JSON | 200, 401, 422 |

### POST /extract — JSON body shapes

**raw_text input:**
```json
{
  "type": "raw_text",
  "text": "<untrusted message text>",
  "city_hint": "Istanbul"
}
```
`city_hint` is optional. `text` is required and must be non-empty.

**post_url input:**
```json
{
  "type": "post_url",
  "url": "https://www.instagram.com/p/abc123/",
  "city_hint": "Istanbul"
}
```
`city_hint` is optional. `url` is required. Fetch failure is non-fatal (200 + StageError in
`errors`, never 500).

### ExtractionResult response (all paths)
```json
{
  "contract_version": "1",
  "places": [ ... ],
  "stats": {
    "messages_parsed": 1,
    "candidates_extracted": 0,
    "places_resolved": 0,
    "resolution_failures": 0
  },
  "errors": [ ... ]
}
```
`errors` is ALWAYS present in the response body, even when `places` is empty. This is required
so the iOS client can diagnose "0 places" runs (Recurring Problem 1 in CLAUDE.md).

---

## Business Logic

1. **Auth (global dependency on the api app).**
   Read `PLACE_EXTRACTOR_API_KEYS` env var (comma-delimited string) at startup; parse into a
   `frozenset[str]` (strip whitespace per key). On every request, read the `X-Api-Key` header;
   return HTTP 401 `{"detail": "Unauthorized"}` if the header is absent or the value is not in
   the set. Do not log the submitted key value at any level.

2. **POST /extract/file — file upload handling.**
   - Accept only filenames ending in `.zip`, `.html`, `.htm`, `.md` (same allow-list as review
     service). Return HTTP 422 for other suffixes with a descriptive detail message.
   - Stream the upload to a temp file inside a configurable upload dir, enforcing
     `api_max_upload_mb` (default 50 MB). Return HTTP 413 if the limit is exceeded.
   - Call `pipeline.run(export_path, city_hint=city_hint)` synchronously in the request
     handler (not a background task — /extract is synchronous by design).
   - Delete the temp file in a `finally` block regardless of pipeline success or failure.
   - Return 200 with `result.model_dump(mode="json")`.

3. **POST /extract (raw_text path).**
   - Validate request body with Pydantic: `type` must equal `"raw_text"`, `text` must be a
     non-empty string.
   - Build a synthetic `NormalizedMessage`:
     ```
     NormalizedMessage(
         conversation="api",
         sender="api",
         sent_at=datetime.utcnow(),
         text=<body.text>,
     )
     ```
   - Call `pipeline.run_messages([msg], city_hint=body.city_hint)`.
   - The returned `stats.messages_parsed` must equal 1 (enforced by `run_messages` counting
     the input list length as `messages_parsed`).
   - Return 200 with `result.model_dump(mode="json")`.

4. **POST /extract (post_url path).**
   - Validate request body: `type` must equal `"post_url"`, `url` must be a non-empty string.
     TODO: decide whether to validate `url` as an HTTP(S) URL at the API layer (recommended:
     yes, with Pydantic `HttpUrl`).
   - Build a synthetic `NormalizedMessage`:
     ```
     NormalizedMessage(
         conversation="api",
         sender="api",
         sent_at=datetime.utcnow(),
         shared_url=<body.url>,
     )
     ```
   - Call `pipeline.run_messages([msg], city_hint=body.city_hint)`. The pipeline's
     `_fetch_captions()` stage will call `InstagramPostFetcher.fetch()` for this message (because
     `shared_url` is set and the URL matches `_is_instagram_post_url()`).
   - Any fetch failure is already caught inside `_fetch_captions()` and turned into a
     `StageError(stage="fetch", ...)`. This propagates into `ExtractionResult.errors`. Response
     is always 200; never re-raise the exception as HTTP 500.
   - Return 200 with `result.model_dump(mode="json")`.

5. **Fetch failure for non-Instagram URLs (post_url path).**
   If `body.url` is not recognized as an Instagram post URL by `_is_instagram_post_url()`, the
   `_fetch_captions()` stage will skip caption fetching (no `shared_url` fetch is attempted for
   non-Instagram URLs per existing logic). The message will be passed to the LLM extractor with
   only a `shared_url` field and no caption text — which will likely yield zero candidates. This
   is acceptable degradation; no special error is raised. TODO: clarify whether non-Instagram
   URLs should return an explicit StageError at the API layer, or whether silent degradation is
   the intended behavior.

6. **pipeline.run_messages() — new library function (no FastAPI dependency).**
   Add to `src/place_extractor/pipeline.py`. Signature:
   ```python
   def run_messages(
       messages: list[NormalizedMessage],
       messages_parsed: int | None = None,
       city_hint: str | None = None,
       settings: Settings | None = None,
       extractor: LLMExtractor | None = None,
       resolver: PlaceResolver | None = None,
       post_fetcher: PostFetcher | None = None,
       seen_links: set[str] | None = None,
       rules: list[TaggingRule] | None = None,
       pre_errors: list[StageError] | None = None,
   ) -> ExtractionResult
   ```
   - `messages_parsed` defaults to `len(messages)` when `None` (API callers pass a single
     synthetic message; `run()` passes the count from the parser before deduplication).
   - `pre_errors` carries parse-stage errors from `run()` (empty for API callers).
   - Internally executes: filter seen links → fetch captions → extract → apply rules → resolve.
   - The existing `run()` is refactored to parse the export file, then delegate everything else
     to `run_messages()`. The public signature of `run()` does not change.
   - This function must NOT import FastAPI or any service module.

7. **Secrets discipline.**
   `ANTHROPIC_API_KEY`, `GOOGLE_PLACES_API_KEY`, and `PLACE_EXTRACTOR_API_KEYS` are read from
   env vars only (Railway environment). None must appear in logs, response bodies, or error
   messages. The api app must not log request bodies (which may contain untrusted user text).

8. **Recurring Problem 1 guard (thinking blocks).**
   Verify that `AnthropicClient.complete` already filters content blocks to text-only:
   `"".join(b.text for b in response.content if b.type == "text")`. If not, fix it in the
   library before wiring up the API. Confirm `llm_max_tokens >= 8192` in `Settings`.

9. **No interaction with the review service.**
   `service/api/main.py` must not import from `service/app/` (no `Job`, `ReviewDraft`,
   `ReviewSession`, `create_review_engine`, etc.). It imports only from `place_extractor.*`
   and the new `service/api/settings.py`.

10. **File not found / parse error on /extract/file.**
    If `pipeline.run()` raises an unhandled exception (e.g. corrupt zip), return HTTP 500 with
    `{"detail": str(exc)}`. This is the only case where a 500 is acceptable; extract-stage
    failures are already non-fatal within ExtractionResult.

---

## New Files

| Path | Purpose |
|------|---------|
| `service/api/__init__.py` | Package marker (empty) |
| `service/api/main.py` | `create_api_app()` factory + `app = create_api_app()` module-level instance |
| `service/api/settings.py` | `ApiSettings(BaseSettings)` — see below |
| `docs/adr/0006-caller-supplied-post-url.md` | ADR documenting scope extension |
| `railway.toml` | Railway deployment config |

### service/api/settings.py — ApiSettings shape

```python
class ApiSettings(BaseSettings):
    api_max_upload_mb: int = Field(default=50)
    # Comma-delimited list of valid API keys; parsed into frozenset at property access.
    place_extractor_api_keys: str = Field(default="")

    model_config = SettingsConfigDict(env_prefix="")

    @property
    def api_key_set(self) -> frozenset[str]:
        return frozenset(k.strip() for k in self.place_extractor_api_keys.split(",") if k.strip())
```

`PLACE_EXTRACTOR_API_KEYS` maps directly (no env prefix for this key, consistent with the brief).

### service/api/main.py — factory shape (pseudocode)

```python
def create_api_app(api_settings: ApiSettings | None = None) -> FastAPI:
    settings = api_settings or ApiSettings()

    async def verify_api_key(x_api_key: str = Header(...)):
        if x_api_key not in settings.api_key_set:
            raise HTTPException(status_code=401, detail="Unauthorized")

    app = FastAPI(
        title="placeExtractor extraction API",
        dependencies=[Depends(verify_api_key)],
    )

    @app.post("/extract/file")
    async def extract_file(file: UploadFile, city_hint: str | None = Form(None)):
        ...  # stream to temp, call pipeline.run(), return result

    @app.post("/extract")
    async def extract_json(body: ExtractRequest):
        ...  # dispatch on body.type

    return app

app = create_api_app()
```

### docs/adr/0006-caller-supplied-post-url.md — required content

The ADR must document:
- **Context**: ADR 0005 restricted unauthenticated caption fetch to URLs already present in the
  user's own export. The /extract API accepts an arbitrary `post_url` from an external caller
  (iOS app, future web client) — the URL was not derived from any parsed export file.
- **Decision**: Allow `InstagramPostFetcher.fetch()` to be called for any caller-supplied HTTPS
  URL on `instagram.com/p/`, `instagram.com/reel/`, or `instagram.com/tv/` paths. All other
  ADR 0005 restrictions remain (unauthenticated only; no private content; no crawling; no Graph
  API; no yt-dlp; failures are non-fatal StageErrors).
- **ToS risk**: Anonymous oEmbed fetches for arbitrary URLs increase the volume of unauthenticated
  requests. Instagram may throttle or block; this is accepted best-effort degradation (StageError,
  never 500). No user credentials or sessions are involved.
- **Reliability expectation**: Fetch success is not guaranteed. 400 "feedback_required" and 429
  responses from Instagram are known failure modes. Proxy/rotating-IP support is explicitly
  deferred. Callers should handle `errors` field in ExtractionResult and not retry immediately.
- **Private post exclusion**: Inherited from ADR 0005. Private posts yield a fetch failure
  StageError; they are never accessible without authentication.

### railway.toml — shape

```toml
[build]
builder = "nixpacks"

[deploy]
startCommand = "uvicorn service.api.main:app --host 0.0.0.0 --port $PORT"
healthcheckPath = "/docs"
healthcheckTimeout = 30
restartPolicyType = "on-failure"
restartPolicyMaxRetries = 3
```

Required Railway env vars (set in Railway dashboard, not in repo):
- `ANTHROPIC_API_KEY`
- `GOOGLE_PLACES_API_KEY`
- `PLACE_EXTRACTOR_API_KEYS` (comma-delimited, e.g. `key-abc,key-def`)
- `PORT` (set automatically by Railway)

---

## Schema Dependencies

None. This lane does not touch any database.

---

## Auth and Permissions

- **Mechanism**: static API key in `X-Api-Key` request header.
- **Key storage**: `PLACE_EXTRACTOR_API_KEYS` env var (comma-delimited for multiple keys).
- **Validation**: FastAPI global `Depends(verify_api_key)` applied to the api app instance.
  The review service app (`service/app/main.py`) is a separate FastAPI instance and is
  unaffected — it has no auth (local-only, not deployed to Railway).
- **No per-user auth**: single-tenant personal scale; OAuth/JWT explicitly out of scope.
- **No rate limiting**: deferred (personal/TestFlight scale); document as a known gap in
  ARCHITECTURE.md.

---

## Acceptance Criteria

- AC1: POST /extract/file with a valid `X-Api-Key` and a multipart instagram export file returns
  200 with `ExtractionResult` JSON (places, stats, errors) and makes zero DB writes.
- AC2: POST /extract with `{"type":"raw_text","text":"..."}` and a valid key returns 200 with
  `ExtractionResult`; `stats.messages_parsed == 1`.
- AC3: POST /extract with `{"type":"post_url","url":"..."}` and a valid key returns 200 even
  when the caption fetch fails; the response body contains a `StageError` with `stage="fetch"`
  in `errors`; `places` is `[]`; HTTP status is 200, not 500.
- AC4: Any request with a missing or invalid `X-Api-Key` header returns 401.
- AC5: `ExtractionResult.errors` is always present in the response body, never omitted, even
  when `places` is empty.
- AC6: POST /extract/file with a file exceeding `api_max_upload_mb` returns 413.
- AC7: The api app is reachable on Railway at a public HTTPS URL (verified via `GET /docs`
  returning 200 after deploy).
- AC8: `docs/adr/0006-caller-supplied-post-url.md` is committed and covers: ToS risk, reliability
  expectation, best-effort degradation, and inherited ADR 0005 exclusions.
- AC9: `ANTHROPIC_API_KEY`, `GOOGLE_PLACES_API_KEY`, and `PLACE_EXTRACTOR_API_KEYS` are read
  from Railway env vars; none appear in any log line or response body.
- AC10: POST /ingest, GET /jobs/*, GET /rules/* on the review service are unaffected (existing
  tests continue to pass).

---

## Out of Scope

- iOS / placeSaver repo changes (separate plan).
- OAuth, JWT, or per-user auth.
- Rotating-IP or proxy support for post_url fetches.
- Review service UI or /ingest flow changes.
- Rate limiting at the API layer (document as known gap).
- Non-Instagram URL support for the post_url input mode.
- Private Instagram post support (inherited exclusion from ADR 0005).
- Async / background-task execution of the pipeline (synchronous only for v1).
