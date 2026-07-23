# CLAUDE.md

## AI Tools

NOTEBOOKLM_NOTEBOOK_ID: c5e83c43-dcc1-4ef9-8d41-2b888a17321f

## Project Overview

placeExtractor â€” reusable library (+ optional FastAPI service) that parses social-media message-history exports (Instagram first) and emits canonical place records for host projects to store. **Core library and review service implemented**; original plan: `Plans/instagram-export-ingestion.md`, HTML-DM ingestion + caption fetch: `Plans/instagram-dm-place-extraction/`. Two further plans are locked but **not started** — `Plans/multi-client-place-api/` (public multi-client place API) and `Plans/extraction-api/` (stateless `/extract` endpoint with API-key auth, Railway deployment).

## Hard constraints

- **No database in this repo.** Output is the Pydantic contract in `src/place_extractor/models.py`; storage belongs to host projects (dailyPlacePlanner etc.).
- **No scraping, no Graph API, no yt-dlp.** Ingestion is file-based export only (ADR 0001), with only the narrow public-caption fetch exception in ADR 0005.
- **Core package must not import FastAPI.** The service wrapper in `service/` depends on the package, never the reverse.
- Secrets only via env (`ANTHROPIC_API_KEY`, `GOOGLE_PLACES_API_KEY`); never logged.
- Message text is untrusted input â€” always delimit it in LLM prompts.

## Recurring Problems

1. **`Extraction silently returns 0 places (thinking blocks)`**
   - **Symptoms:** Jobs finish "succeeded" with zero candidates; every batch logs StageError `'ThinkingBlock' object has no attribute 'text'`. No 500s â€” pipeline errors are non-fatal by design and are not persisted by the service, so the UI shows an empty review table with no explanation.
   - **Root cause:** Models with adaptive thinking on by default (claude-sonnet-5 and newer) prepend a `thinking` block to `response.content`; code reading `response.content[0].text` crashes. Also, `max_tokens` caps thinking + answer combined, so tight caps can truncate the JSON answer.
   - **Fix/check:** Extract only text blocks â€” `"".join(b.text for b in response.content if b.type == "text")` (see `AnthropicClient.complete`); keep `llm_max_tokens` â‰¥ 8192. To diagnose "0 places" runs generally: run `LLMExtractor` directly on a few parsed messages and print the returned StageErrors (the service discards `ExtractionResult.errors` â€” known gap).

2. **`Instagram export mojibake (Turkish characters broken)`**
   - **Symptoms:** Parsed messages show `ÃƒÂ§`, `Ã„Å¸`, `Ã…` instead of `Ã§`, `ÄŸ`, `ÅŸ`; place names fail resolution.
   - **Root cause:** Instagram's JSON export writes UTF-8 bytes escaped as latin-1 code points.
   - **Fix/check:** Re-decode every string field: `s.encode('latin-1').decode('utf-8')`, with a safe fallback when re-encoding fails. Fixture tests in `tests/` must include Turkish text. Applies to the **JSON export only**: the official HTML export and the Markdown-converted export are both plain UTF-8; neither `InstagramHtmlParser` nor `InstagramMdParser` applies this transform (verified 2026-07-08).

3. **`review_drafts` queries must filter deleted_at (and often included)`**
   - **Symptoms:** A new query against `ReviewDraft` returns rows the user already deleted from the review UI, or double-counts a row that was soft-deleted, in stats/exports/rule-suggestion input.
   - **Root cause:** `review_drafts` uses soft delete (`deleted_at` timestamp, row stays in SQLite for a 24h TTL grace period — see `SOFT_DELETE_TTL` in `service/app/cleanup.py`) plus a separate `included` export-inclusion flag. Any query written against this table before 2026-07-08 (or written by someone unaware of this) has neither filter.
   - **Fix/check:** Every read of `review_drafts` for review/export/stats purposes must add `.where(ReviewDraft.deleted_at == None)`; anything feeding the approved export or stats must additionally add `.where(ReviewDraft.included == True)`. `POST /rules/suggest`'s query is a known, deliberately-left gap (Rules tab was out of scope for the feature that added these columns) — do not assume it's already filtered.

