# ADR 0001 — File-based export ingestion (no Graph API, no scraping)

**Status:** Accepted (user decision, 2026-07-06)

## Context

The originating plan (myProjectTeam planner logs, 2026-04-29) proposed Instagram Graph API polling with session-based scraping as fallback. The Graph API only exposes DMs for business/creator accounts after Meta app review; session-based scraping violates Instagram ToS and risks account bans.

## Decision

Ingest the official Instagram data export ("Download your information" → `messages/inbox/*/message_*.json`), uploaded/provided by the user as a file.

## Consequences

- Works for personal accounts, no API approval, no ban risk, no rate limits.
- Not real-time — data is as fresh as the last export. Acceptable for the recommendation use case.
- `MessageParser` protocol keeps a slot open for a future Graph API adapter without core changes.
