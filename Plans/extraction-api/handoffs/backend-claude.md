Implement the **backend** lane of **Stateless /extract API with API-key auth, three input types, Railway deployment** (plan slug: `extraction-api`).

## Read first (frozen spec + context)
- **Spec (implement exactly):** `Plans/extraction-api/backend.md`
- **Brief:** `Plans/extraction-api/2026-07-22-summary.md`
- **Conventions:** `CLAUDE.md` (hard constraints + Recurring Problems), `AGENTS.md`
- **Cross-lane — database (Schema Changes):** NONE. No DB in this repo; `/extract` is stateless.

## Non-negotiables (from CLAUDE.md / AGENTS.md)
- **Core package must NOT import FastAPI.** New code lives in `service/api/` and imports only `place_extractor.*` + `service/api/settings.py`. It must NEVER import `service/app/` (no `Job`, `ReviewDraft`, `ReviewSession`, `create_review_engine`).
- **No database.** `/extract` is fully stateless; must not touch the `review_drafts` SQLite DB.
- **Secrets via env only** (`ANTHROPIC_API_KEY`, `GOOGLE_PLACES_API_KEY`, `PLACE_EXTRACTOR_API_KEYS`); never logged, never in response bodies; do not log request bodies (untrusted text).
- **Untrusted input:** `raw_text` and fetched captions must be delimited in LLM prompts.
- **Recurring Problem 1 (thinking blocks):** confirm `AnthropicClient.complete` joins only text blocks; keep `llm_max_tokens >= 8192`. The `/extract` response MUST always include `stats` + `errors` (unlike the review service, which discards them).

## Build order
1. **Refactor** `src/place_extractor/pipeline.py`: add `run_messages(messages, messages_parsed=None, ..., pre_errors=None)` (pure library, no FastAPI). Refactor `run()` to parse then delegate; public signature of `run()` unchanged.
2. `service/api/settings.py`: `ApiSettings(BaseSettings)` with `api_max_upload_mb` + `place_extractor_api_keys` → `api_key_set` frozenset property (see spec).
3. `service/api/main.py`: `create_api_app()` factory with a **global** `Depends(verify_api_key)` (X-Api-Key). Routes: `POST /extract/file` (multipart UploadFile + optional `city_hint` form field) and `POST /extract` (JSON body, `type` discriminator: `raw_text` | `post_url`). Fetch failures → StageError, never 500.
4. `docs/adr/0006-caller-supplied-post-url.md` — required content spelled out in spec §"docs/adr/0006 required content".
5. `railway.toml` (nixpacks + uvicorn start command; see spec).

## Working rules
- Spec is frozen. **Resolve these open items with the user BEFORE coding the affected branch** (see `status.md` Open Items): (#3) non-Instagram URL in `post_url` mode → recommended HTTP 422; (#4) `city_hint` form-field vs query-param for `/extract/file`.
- Run tests after each step and confirm they pass. Existing review-service tests (AC10) must stay green.
- Append a completion note to `Plans/extraction-api/status.md` (backend row) when done; add a Drift Log entry if any spec item needed clarification.

---
_Paste into a Claude Code session at the project root. No external relay needed._
