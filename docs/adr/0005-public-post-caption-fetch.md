# ADR 0005 — Narrow exception: unauthenticated fetch of public post captions

**Status:** Accepted (user decision, 2026-07-08)

## Context

ADR 0001 forbids Graph API polling and scraping for *message-history ingestion* — that stays file-based. But DM exports contain shared Instagram posts where the place information (bay, beach, restaurant, viewpoint) lives in the post's caption, which the export does not include. Without fetching the caption, the LLM extraction stage only sees the share title, which is often too thin to identify a place. The friend's shared posts are from public accounts (user confirmation, 2026-07-08), and as of June 2026 Instagram's oEmbed endpoint serves public content tokenless — no app review, no login session, no credentials.

## Decision

Allow a single, narrowly scoped network enrichment step: a `PostFetcher` stage may fetch caption/description text for a `shared_url` found in an already-exported message, using unauthenticated HTTP only (oEmbed first, public post page as fallback).

Explicitly still forbidden:

- Any authenticated or session-based access (login cookies, Playwright sessions, credentials).
- Fetching anything not reachable from a `shared_url` in the user's own export (no crawling, no feed/profile enumeration).
- Graph API and yt-dlp, unchanged from ADR 0001.

## Consequences

- Extraction quality improves for shared posts; message-history ingestion itself remains file-based per ADR 0001.
- No credentials to store, no ban risk to a user account — requests are anonymous.
- Fetches fail whenever a post is deleted, goes private, or Instagram tightens anonymous access; failures are non-fatal `StageError`s (`stage="fetch"`) and the pipeline falls back to export-only text for that message.
- Fetched captions are untrusted input and must be delimited in LLM prompts exactly like message text (CLAUDE.md hard constraint).
- If the friend's account ever goes private, this stage silently degrades to fallback-only; supporting private content would require a new ADR, not an extension of this one.
