# Research — multi-client-place-api

**Project**: placeExtractor
**Notebook**: c5e83c43-dcc1-4ef9-8d41-2b888a17321f
**Date**: 2026-07-21
**Query**: Research the planned feature "multi-client-place-api" — a general-purpose public HTTP API accepting (a) an uploaded Instagram conversation export file OR (b) a single Instagram/TikTok post URL, returning places mentioned in that content; with optional content-type hints (venue/business vs location/natural area, later extensible to recipe or product/device) and optional geographic hints (country/city/state); callable from an iPhone app and a separate website, so auth/security must span multiple untrusted client types.

---

## 1. Existing service layer (`service/`)

**Endpoints today:**
- `POST /ingest` — upload an export file, start a job
- `GET /jobs/{id}` — status + result
- `PATCH /jobs/{id}/review/{draft_id}/included` — toggle inclusion
- `DELETE /jobs/{id}/review/{draft_id}` — single soft-delete
- `POST /jobs/{id}/review/bulk-delete` — bulk soft-delete
- `POST /jobs/{id}/approve` — finalize/export the batch
- `POST /rules/suggest` — LLM diff-based rule proposals

**Job model:** upload a `.zip`, `.html`/`.htm`, or `.md` export → job starts → **asynchronous** processing; consumers **poll** `GET /jobs/{id}` for `pending/running/succeeded/failed`. Final result is a downloaded `ExtractionResult` JSON contract from `/approve`.

**Authentication: NONE exists today.** Multi-user auth and permissions are explicitly documented as out of scope — the service is framed as a "single-user local dev/test tool" (`Plans/review-frontend-rules/2026-07-06-summary.md`, `Plans/instagram-dm-place-extraction/2026-07-08-summary.md`). This feature must design the entire auth/security model from scratch.

## 2. Core library contract (`src/place_extractor/`)

**Models:** `NormalizedMessage` (parser output: `conversation`, `sender`, `sent_at`, `text`, `shared_url`, `share_title`) → `PlaceCandidate` (LLM output: name, keywords, user comment, confidence) → `ResolvedPlace` (canonical, with `place_id`) — all wrapped in `ExtractionResult`, plus `StageError`.

**Pipeline:** parse (`MessageParser` protocol) → fetch (optional `PostFetcher`, ADR 0005) → extract (`LLMExtractor`) → resolve (`PlaceResolver`, Google Places by default) → post-process (deterministic rules applied).

**Current `run()` signature:** `run(export_path, city_hint, settings, extractor, resolver, post_fetcher, seen_links, rules)`. Note `known_places` was removed 2026-07-08 (Drift Log). `_parser_for()` dispatches on file suffix: `.html`/`.htm` → `InstagramHtmlParser`, else `InstagramJsonParser`.

**Parsers:** `InstagramJsonParser`, `InstagramHtmlParser`, `InstagramMdParser` — all implement `MessageParser`.

**Error philosophy:** per-item failures never abort a run; each stage records `StageError` and continues. External calls retry ≤3 with exponential backoff. **Known gap:** the FastAPI service silently discards `ExtractionResult.errors`.

**Extension points** (`ARCHITECTURE.md`): `parsers.base.MessageParser`, `fetching.base.PostFetcher`, `resolution.base.PlaceResolver`, `extraction.providers.LLMClient` (routed by `llm_model` prefix — `gemini/*` → Gemini, else Anthropic; transient errors normalized to `RetryableLLMError`). Prompt contracts live in `extraction/prompts.py`.

## 3. ADR 0005 scope — public post caption fetch

**Permits:** a single, narrowly scoped network enrichment step. `PostFetcher` may fetch caption/description text for a `shared_url` **found in an already-exported message**, using unauthenticated HTTP only (oEmbed first, public post page as fallback).

**Forbids:**
- Any authenticated or session-based access (login cookies, Playwright sessions, credentials)
- Fetching anything **not reachable from a `shared_url` in the user's own export** — no crawling, no feed/profile enumeration
- Graph API and yt-dlp (unchanged from ADR 0001)
- Private content (would require a new ADR)

**TikTok: NOT documented.** ADR 0005 and every related document mention only Instagram's oEmbed endpoint and public Instagram posts/reels.

> ⚠️ **Direct conflict with this feature.** Accepting a bare post URL submitted through an API — with no export file behind it — is exactly the "not reachable from a `shared_url` in the user's own export" case ADR 0005 forbids. Adding TikTok compounds it. This needs a **new ADR (0006)**, not an assumed extension of 0005. Precedent: the `instagram-dm-place-extraction` feature refused to treat the task description as automatic authorization to override a written hard constraint and drafted ADR 0005 first.

## 4. Hard constraints binding this feature

| Constraint | Status for this feature |
|---|---|
| **No database in this repo** | Applies to core `src/place_extractor/`. Final `ResolvedPlace` domain data belongs to host projects (ADR 0003). |
| **Core must not import FastAPI** | `service/` depends on the core package, never the reverse. All API/auth/persistence logic lives in `service/`. |
| **Host-owned storage (ADR 0003)** | Addendum (2026-07-06) permits `service/`-scoped SQLite **strictly for review-tooling data**: job records, review sessions, edit history, pending-review drafts, rules. TTL-purged, never the domain-data system of record. |
| **Secrets only via env** | `ANTHROPIC_API_KEY`, `GOOGLE_PLACES_API_KEY`; never logged. API keys/tokens for the new auth model inherit this rule. |
| **Untrusted input delimiting** | Message text *and* fetched captions must be delimited in `<messages>` tags in LLM prompts. API-supplied hints (country/city/state, content-type) become a new untrusted input surface. |

**Open scope question:** do API tokens/clients/rate-limit counters count as "review-tooling data" under the ADR 0003 addendum, or do they need their own addendum/ADR? Not documented.

## 5. Prompt structure, taxonomy, and existing hints

- **Prompt structure:** untrusted text delimited in `<messages>` tags. Approved user rules injected as few-shot hints.
- **Taxonomy:** extracted places may be "any visitable location type" — place, bay, beach, natural spot, viewpoint, restaurant. There is **no formal enum** distinguishing venue/business from natural area; it's an open-ended example list in `extraction/prompts.py`.
- **Content-type hints (recipe / product / device):** **NOT documented anywhere** — no model, prompt, or plan mentions them. Fully greenfield.
- **Geographic hints:** partially exist. `pipeline.run()` already accepts a `city_hint` parameter. There is **no** `country` or `state` hint today.

## 6. Risks, gotchas, and open questions

**Inherited gotchas (see CLAUDE.md `## Recurring Problems`):**
1. **Thinking blocks** — claude-sonnet-5+ prepends a thinking block; read only `type == "text"` blocks. Keep `llm_max_tokens` ≥ 8192.
2. **Instagram JSON mojibake** — JSON export only; HTML and MD exports are plain UTF-8 (verified 2026-07-08).
3. **Soft-delete filtering** — every `review_drafts` read needs `.where(deleted_at == None)`, plus `.where(included == True)` for export/stats. `POST /rules/suggest` is a known unfiltered gap.

**Feature-specific risks:**
- **Anonymous oEmbed failure rate:** ~5% (mostly 400/403) under sequential load. Non-fatal today because a file export provides fallback text. **For a single-URL API request there is no fallback** — a fetch failure means an empty response with nothing to degrade to. Needs an explicit error contract.
- **Async vs sync mismatch:** the existing pipeline is job-based and polled. A single-URL request from a mobile app plausibly wants a synchronous response. Two different response shapes may be needed.
- **`run()` expects `export_path`:** the pipeline is file-path-driven. Accepting a bare URL requires either a synthetic single-message path into the pipeline or a new entry point in core.
- **Public exposure:** every threat the "single-user local dev/test tool" framing deliberately ignored now applies — authN/authZ, rate limiting, upload size/type limits, SSRF via user-supplied URLs, cost control on LLM + Google Places calls, and CORS for the browser client.

**Open questions for the team:**
1. Does a new ADR (0006) authorize bare-URL and TikTok ingestion, and what exactly does it permit/forbid?
2. What auth model spans an iPhone app and a website (API keys? OAuth/OIDC? per-client tokens?) — nothing is documented.
3. Do the new API-layer tables fit the ADR 0003 addendum's "review-tooling data" grant, or do they need their own amendment?
4. Is the content-type hint a filter on output, a prompt steer, or a routing decision selecting different extractors?
5. Sync vs async: one endpoint with both modes, or two distinct endpoints?
