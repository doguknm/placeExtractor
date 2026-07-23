# Handoff — tests-other lane (Claude)

Paste the block below into a Claude Code session opened at the project root.

`````
Implement the **tests-other** lane (unit + integration) of **Multi-client Public Place API**.

## Spec (frozen)

Read these in full before writing tests:
- `Plans/multi-client-place-api/tests-other.md` — the lane spec: a per-AC test table, the inherited
  gotcha regression guards, and the required fixture list
- `Plans/multi-client-place-api/backend.md` — what you are testing (endpoints table, business logic)
- `Plans/multi-client-place-api/2026-07-21-summary.md` — the brief

Write every test in the lane spec's table. External HTTP (oEmbed, Anthropic, Google Places) is
mocked at the httpx or client-class level — this lane never makes a real network call.

## Cross-lane acceptance criteria (read-only)

From `Plans/multi-client-place-api/backend.md` — **Acceptance Criteria**:

- AC1: POST /ingest accepts `content_focus`, `country_hint`, `state_hint`. With none set, output is
  byte-for-byte identical to before.
- AC2: POST /extract/url returns `{places:[...], errors:[...]}` synchronously — no job_id, no
  polling, no ReviewDraft records.
- AC3: Every endpoint returns 401 for a missing or unrecognised `X-API-Key`. Key values never appear
  in logs or error responses.
- AC4: Per-client per-minute rate limiting, env-configured, default 60 RPM each; exceeding → 429.
- AC5: CORS headers present for origins in `PLACE_EXTRACTOR_CORS_ORIGINS`; absent/empty var → no
  CORS headers.
- AC6: POST /extract/url returns 422 `unsupported_platform` for any domain outside
  `{instagram.com, www.instagram.com, tiktok.com, www.tiktok.com}`, **before** any network request.
- AC7: `ContentFocus` is a StrEnum in `src/place_extractor/models.py` with `venue` and
  `natural_area`. When provided, the system prompt gains a focus instruction block. No places dropped.
- AC8: Adding a new `ContentFocus` value requires only appending to the enum and adding one
  `_FOCUS_LABELS` entry — no structural change anywhere else.
- AC9: `country_hint` and `state_hint` reach both the prompt builder's geographic block and the
  `PlaceResolver` call, via `run()` and `run_url()`.
- AC10: POST /extract/url returns 502 `{"error":"fetch_failed","detail":"..."}` when oEmbed yields no
  caption. Never 200-with-empty-list for a fetch failure.
- AC11: TikTok spike documented in ADR 0006; pass → enabled, fail → 422 `tiktok_not_yet_supported`.
- AC12: `docs/adr/0006-bare-url-ingestion.md` exists and covers all required sections.
- AC13: CHANGELOG.md, README.md, ARCHITECTURE.md updated.

From `Plans/multi-client-place-api/database.md` — **Acceptance Criteria**:

- AC-DB1: The service starts and operates correctly with no database migration run for this feature.
- AC-DB2: The existing migration history is unmodified.

## Project conventions (project CLAUDE.md — hard constraints)

- **Core package must not import FastAPI.** Assert this directly: AC7 requires a test that imports
  `ContentFocus` from `place_extractor.models` and proves no FastAPI import is pulled in.
- Secrets only via env; never logged. AC3's log-capture test is the enforcement point — assert the
  raw key value appears in no emitted log record during a 401.
- Message text is untrusted input — always delimited in LLM prompts. Assert fetched captions land
  inside `<messages>` tags, same as export text.

## Recurring Problems — two are explicit regression guards in this lane

1. **Thinking blocks.** Mock an Anthropic response with a leading `ThinkingBlock` followed by a
   `TextBlock`; assert only the text content is returned and no `AttributeError` is raised. Verify
   the guard covers the new `run_url()` extraction path, not just the batch path.
2. **`review_drafts` soft-delete.** Assert the `POST /extract/url` router issues no SQLite query
   against `review_drafts` at all — the URL path has no review workflow by design.
3. **Instagram JSON mojibake** applies to the JSON export only. Do not add latin-1 re-decoding
   expectations to oEmbed caption fixtures — those are plain UTF-8.

## Fixtures required (from the lane spec)

`fake_oembed_caption`, `fake_place_candidate`, `fake_resolved_place`,
`test_api_key_web = "test-key-web"`, `test_api_key_ios = "test-key-ios"`,
and `app_with_low_rate_limit` (a `TestClient` with `PLACE_EXTRACTOR_RATE_LIMIT_WEB_RPM=5`).

Include Turkish text in at least one caption fixture — it is the project's standing encoding check.

## Working rules

- Spec is frozen. Raise blockers before changing scope.
- TikTok-specific tests are **out of scope** until the spike passes and `TIKTOK_ENABLED=True`.
- AC11's spike itself is manual (a `curl`), not an automated test — assert only that ADR 0006
  documents the outcome.
- Run the suite after each step and confirm it passes. If a test fails because the backend lane is
  incomplete, say so plainly rather than weakening the assertion.
- This lane may run in parallel with tests-e2e, but needs the backend lane merged first.
- Update `Plans/multi-client-place-api/status.md` when complete, with a Drift Log entry for anything
  that needed clarification.
`````

---

Paste the block above into this Claude Code session (or a new one) as your next message.
No external relay needed. Playwright belongs to this lane, not to tests-e2e.
