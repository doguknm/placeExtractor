# Handoff — backend lane (Claude)

Paste the block below into a Claude Code session opened at the project root.

`````
Implement the **backend** lane of **Multi-client Public Place API**.

## Spec (frozen)

Read these files in full before writing any code. They are the frozen scope:
- `Plans/multi-client-place-api/backend.md` — the lane spec (endpoints table, business logic, ACs)
- `Plans/multi-client-place-api/2026-07-21-summary.md` — the brief
- `Plans/multi-client-place-api/research.md` — architecture dossier (existing service, ADR constraints)
- `Plans/multi-client-place-api/status.md` — Open Items 7 and 8 need resolving during implementation

Do not restate the spec back to me. Read it, then start at step 1 of its Implementation Order.

## Two hard gates — do not skip

**Gate 1 — ADR 0006 must be written and accepted before ANY bare-URL fetching code merges.**
ADR 0005 explicitly forbids "fetching anything not reachable from a `shared_url` in the user's own
export." A bare API-submitted URL is exactly that case. Write `docs/adr/0006-bare-url-ingestion.md`
first, covering: scope of the permission, both platforms, TikTok ToS review note (with URL and
conclusion), SSRF mitigations, spike outcome, tokenless-oEmbed rate-limit risk, and the
`PLACE_EXTRACTOR_URL_INGESTION_ENABLED` rollback flag. Stop and show me the ADR before continuing.

**Gate 2 — TikTok oEmbed spike must complete before any TikTok-specific code ships.**
Run `curl "https://www.tiktok.com/oembed?url=<a real public TikTok video URL>"`. Confirm whether the
response contains `title`/`description` text rich enough to extract place names from. Record the
actual response fields in ADR 0006. `TIKTOK_ENABLED` stays `False` until this is documented.
If the spike shows no usable caption text, TikTok URLs return 422 `tiktok_not_yet_supported` and
TikTok work is deferred — do not improvise a scraping fallback.

## Project conventions (project CLAUDE.md — hard constraints)

- **No database in this repo.** Output is the Pydantic contract in `src/place_extractor/models.py`;
  storage belongs to host projects.
- **No scraping, no Graph API, no yt-dlp.** File-based export only (ADR 0001), plus the narrow
  public-caption fetch exception in ADR 0005 — and now ADR 0006 for bare URLs.
- **Core package must not import FastAPI.** `service/` depends on the package, never the reverse.
  `ContentFocus` and `FetchFailedError` go in core and must stay FastAPI-free. Auth, CORS, rate
  limiting, URL validation, and the oEmbed cache live in `service/` only.
- Secrets only via env; **never logged**. API key values inherit this: never in logs, never in error
  response bodies, never in response headers. Only the resolved client name (`"ios"`/`"web"`)
  propagates downstream.
- **Message text is untrusted input — always delimit it in LLM prompts.** Captions fetched from a
  bare URL are equally untrusted and go in `<messages>` tags exactly like export text.

## Recurring Problems (project CLAUDE.md — check before debugging)

1. **Extraction silently returns 0 places (thinking blocks).** claude-sonnet-5 and newer prepend a
   `thinking` block to `response.content`; code reading `response.content[0].text` crashes. Extract
   only text blocks: `"".join(b.text for b in response.content if b.type == "text")`. Keep
   `llm_max_tokens` ≥ 8192 — `max_tokens` caps thinking + answer combined.
2. **Instagram export mojibake.** JSON export writes UTF-8 bytes escaped as latin-1; re-decode with
   `s.encode('latin-1').decode('utf-8')` and a safe fallback. Applies to the **JSON export only** —
   HTML and Markdown exports are plain UTF-8. oEmbed captions are plain UTF-8; do not apply it there.
3. **`review_drafts` queries must filter `deleted_at` (and often `included`).** Soft delete plus an
   `included` flag. Every read for review/export/stats needs `.where(ReviewDraft.deleted_at == None)`;
   export/stats additionally need `.where(ReviewDraft.included == True)`. The `POST /extract/url` path
   must not touch `review_drafts` at all.

## Architecture reference (AGENTS.md / ARCHITECTURE.md)

Pipeline: parse (`MessageParser`) → fetch (`PostFetcher`, ADR 0005) → extract (`LLMExtractor`) →
resolve (`PlaceResolver`, Google Places) → deterministic rules post-processing.
Models: `NormalizedMessage` → `PlaceCandidate` → `ResolvedPlace`, wrapped in `ExtractionResult`
with non-fatal `StageError` entries.
Extension points: `parsers.base.MessageParser`, `fetching.base.PostFetcher`,
`resolution.base.PlaceResolver`, `extraction.providers.LLMClient`. Prompts live in
`extraction/prompts.py`.
Error philosophy: per-item failures never abort a run — record a `StageError` and continue.
External calls retry ≤3 with exponential backoff.

Note the deliberate exception in this feature: `POST /extract/url` has **no fallback text** when the
fetch fails, so it returns HTTP 502 rather than degrading to an empty 200. That is intentional and
specified in AC10.

## Cross-lane context (read-only)

From `Plans/multi-client-place-api/database.md` — **Schema Changes**:

> None.
>
> No migration file is needed. API keys live in env vars; rate-limit counters live in an in-memory
> sliding window; the oEmbed cache is an in-memory dict. The existing SQLite schema (`jobs`,
> `review_drafts`, `rules`) is untouched, and `POST /extract/url` creates no job and no
> `ReviewDraft` rows by design.

## Open items to resolve with me, not unilaterally

- **Open Item 7**: should deterministic rules post-processing apply to the `run_url()` path? The plan
  recommends excluding it. Confirm with me before implementing either way.
- **Open Item 8**: verify whether `city_hint` is already threaded to the `PlaceResolver`'s Google
  Places call, or is prompt-only. If it is prompt-only, closing that gap is in scope here — tell me
  what you find before changing the resolver interface.

## Working rules

- Spec is frozen. If you find it wrong or contradictory, STOP, describe the issue precisely, and wait.
- Implement only what the spec lists. Anything under "Out of Scope" stays out — in particular no
  OAuth/PKCE, no user identity, no API keys in SQLite, no output filtering on `content_focus`.
- Run the test suite after each meaningful step; do not batch changes before testing.
- Do not reformat or refactor code outside the direct path of your changes.
- When done, update `Plans/multi-client-place-api/status.md`: tick the gate checklist, set the
  backend row's status, and add a Drift Log entry for anything that needed clarification mid-flight.
`````

---

Paste the block above into this Claude Code session (or a new one) as your next message.
No external relay needed. Run this lane **first** — `tests-other` and `tests-e2e` depend on it.
