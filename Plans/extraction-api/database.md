# Database — Stateless /extract API with API-key auth, three input types, Railway deployment

**Lane**: database
**Tool**: Codex CLI
**Status**: not started
**Brief**: ./2026-07-22-summary.md
**Implements before**: backend.md

## Goal

Out of scope for this feature. The hard repo constraint "No database in this repo" (CLAUDE.md,
AGENTS.md) applies without exception. POST /extract is fully stateless — no Job, ReviewSession,
or ReviewDraft rows are created. The existing SQLite review DB is untouched. No migrations, no
schema files, and no backfill scripts are needed.

## Schema Changes

None.

## Indexes and Constraints

None.

## Data Backfill

None.

## Migration Strategy

None.

## Acceptance Criteria

None owned by this lane.

## Out of Scope

- Any schema changes to the existing review DB.
- Any new database, cache, or persistent store in this repo.
- Job-tracking tables for /extract (stateless by design — results are returned synchronously).
