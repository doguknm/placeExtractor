# Database — Multi-client Public Place API

**Lane**: database
**Tool**: Codex CLI
**Status**: not started
**Brief**: ./2026-07-21-summary.md
**Implements before**: backend.md

## Goal

Out of scope for this feature.

## Rationale

No schema changes are required. The recommended approach (from the brief and the project PM) keeps all new state out of SQLite:

- **API keys** live in env vars (`PLACE_EXTRACTOR_API_KEY_IOS`, `PLACE_EXTRACTOR_API_KEY_WEB`). They are not stored in the database. This sidesteps the ADR 0003 addendum question of whether key records qualify as "review-tooling data."
- **Rate-limit counters** are held in an in-memory sliding-window structure in `service/app/rate_limiter.py`. They reset on service restart, which is acceptable for per-minute limits. No SQLite table is needed.
- **oEmbed response cache** is an in-memory dict in `service/app/url_cache.py` (TTL 300 s, max 256 entries). No persistence required.

The existing SQLite schema (`jobs`, `review_drafts`, `rules`) is untouched. The single-URL extraction path (`POST /extract/url`) creates no job records and no `ReviewDraft` rows by design.

## Schema Changes

None.

## Indexes and Constraints

None.

## Data Backfill

None.

## Migration Strategy

None. No migration file is needed.

## Acceptance Criteria

- AC-DB1: The service starts and operates correctly with no database migration run as part of this feature.
- AC-DB2: The existing migration history is unmodified.

## Out of Scope

- API key table.
- Rate-limit counter table.
- oEmbed cache table.
- Any new column on `jobs` or `review_drafts`.

## Post-implementation Flag for User

If per-key metadata (e.g., `last_used_at`, `is_active` for rotation without restart) is ever needed, those columns do not qualify under the ADR 0003 addendum ("strictly scoped to review-tooling data"). An ADR 0003 amendment would be required before adding them. Raise this with the user if key rotation comes up as a requirement.
