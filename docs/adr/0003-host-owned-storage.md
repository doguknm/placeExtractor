# ADR 0003 — Host projects own storage

**Status:** Accepted (user decision, 2026-07-06)

## Context

The originating plan gave the recommender its own Postgres schema (places, embeddings, ingestion logs). dailyPlacePlanner already has a canonical `place` table (Google `place_id` PK), a pgvector embedding pipeline, and a translate-first architecture — duplicating that here would create two sources of truth.

## Decision

placeExtractor emits a versioned Pydantic/JSON contract (`ExtractionResult` → `ResolvedPlace[]`) and stores nothing. Each host maps records into its own schema; idempotency key is `shared_url`, else `(provider, place_id)`.

## Consequences

- The system stays portable and stateless; no migrations, no DB ops.
- Hosts must write a (small) mapping layer — documented per host in `docs/`.
- The optional service keeps only ephemeral job state (filesystem/in-memory), not domain data.

**Addendum (2026-07-06, review-frontend-rules feature):** The optional `service/` wrapper may maintain a local SQLite store, but strictly scoped to *review-tooling data*: job records, review sessions, per-field edit history, pending-review drafts, and reusable extraction rules (status pending/approved/rejected). This store is not the domain-data system of record -- final `ResolvedPlace[]` output is still handed to hosts as the versioned JSON contract on approval, and review-tooling rows are purged on a TTL (see `Plans/review-frontend-rules/database.md`), not retained as permanent storage of place data.
