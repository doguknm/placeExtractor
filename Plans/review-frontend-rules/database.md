# Database — Review Frontend + Rule-Learning System

**Lane**: database
**Tool**: Codex CLI
**Status**: not started
**Brief**: ./2026-07-06-summary.md
**Implements before**: backend.md

## Goal

Stand up a local SQLite store scoped strictly to `service/`'s review-tooling data (jobs, review sessions, per-field edit history, rules, pending-review drafts), as authorized by the amendment to ADR 0003 that this lane's Task 0 documents. This store must never hold the final `ResolvedPlace` domain-data contract as a long-term system of record — that principle in ADR 0003 is unchanged, only its scope is clarified.

## Task 0 — ADR 0003 amendment (do before or alongside schema work)

Add a dated addendum to `docs/adr/0003-host-owned-storage.md`'s "Consequences" section (do not rewrite the Decision — the core principle stands):

> **Addendum (2026-07-06, review-frontend-rules feature):** The optional `service/` wrapper may maintain a local SQLite store, but strictly scoped to *review-tooling data*: job records, review sessions, per-field edit history, pending-review drafts, and reusable extraction rules (status pending/approved/rejected). This store is not the domain-data system of record — final `ResolvedPlace[]` output is still handed to hosts as the versioned JSON contract on approval, and review-tooling rows are purged on a TTL (see `Plans/review-frontend-rules/database.md`), not retained as permanent storage of place data.

Also update `Plans/instagram-export-ingestion.md` Step 7 to reference this store instead of "No DB — in-memory/filesystem job store is enough for v1" (coordinate with backend.md Task 0, same edit — do not duplicate conflicting wording between the two lane files' Task 0s).

`TODO:` confirm with the human reviewer whether the ADR amendment should instead be a new superseding `docs/adr/0005-review-tooling-storage.md` rather than an addendum in place — the brief allows either ("update ... or a new ADR 0005"); this plan defaults to an in-place addendum since the core decision is not reversed, only scoped, but a dedicated new ADR is equally valid if the reviewer prefers ADRs to stay immutable once accepted.

## Schema Changes

Engine: SQLite via SQLModel (pydantic-based, consistent with the core package's existing pydantic v2 usage and with the PEGADocRag reference implementation's `rule` table shape). Single file, e.g. `service/data/review.db` (path configurable via a `service`-scoped setting, gitignored, created on first run).

```sql
-- forward

CREATE TABLE jobs (
    id              TEXT PRIMARY KEY,
    export_filename TEXT NOT NULL,
    city_hint       TEXT,
    status          TEXT NOT NULL CHECK (status IN ('pending','running','succeeded','failed')),
    error_message   TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

CREATE TABLE review_sessions (
    id          TEXT PRIMARY KEY,
    job_id      TEXT NOT NULL REFERENCES jobs(id),
    status      TEXT NOT NULL CHECK (status IN ('open','approved')),
    created_at  TEXT NOT NULL,
    approved_at TEXT
);

CREATE TABLE review_drafts (
    id              TEXT PRIMARY KEY,
    session_id      TEXT NOT NULL REFERENCES review_sessions(id),
    candidate_index INTEGER NOT NULL,
    original_json   TEXT NOT NULL,
    current_json    TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

CREATE TABLE edit_history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    draft_id    TEXT NOT NULL REFERENCES review_drafts(id),
    field_name  TEXT NOT NULL,
    old_value   TEXT,
    new_value   TEXT,
    edited_at   TEXT NOT NULL
);

CREATE TABLE rules (
    id          TEXT PRIMARY KEY,
    status      TEXT NOT NULL CHECK (status IN ('pending','approved','rejected')),
    rule_type   TEXT NOT NULL CHECK (rule_type IN ('keyword','regex')),
    pattern     TEXT NOT NULL,
    field       TEXT NOT NULL CHECK (field IN ('category_hint','keywords','resolution_confidence')),
    action      TEXT NOT NULL CHECK (action IN ('set_category','add_keyword','boost_confidence')),
    value       TEXT,
    source      TEXT NOT NULL CHECK (source IN ('manual','llm_suggested')),
    rationale   TEXT,
    created_at  TEXT NOT NULL,
    decided_at  TEXT
);

-- rollback

DROP TABLE edit_history;
DROP TABLE review_drafts;
DROP TABLE review_sessions;
DROP TABLE jobs;
DROP TABLE rules;
```

## Indexes and Constraints

- `CREATE INDEX idx_jobs_status ON jobs(status);` — job-listing/cleanup queries filter by status.
- `CREATE INDEX idx_review_drafts_session ON review_drafts(session_id);` — the review-table read (`GET /jobs/{id}/review`) is always scoped to one session.
- `CREATE INDEX idx_edit_history_draft ON edit_history(draft_id);` — rule-suggestion diffing walks edit history per draft.
- `CREATE INDEX idx_rules_status ON rules(status);` — both the Rules tab list view and the "load approved rules for a new job" query (backend.md business logic #2/#8) filter by status.
- Foreign keys (`job_id`, `session_id`, `draft_id`) enforced at the application layer via SQLModel relationships; enable `PRAGMA foreign_keys = ON` per connection since SQLite does not enforce FKs by default.
- No unique constraint needed on `rules.pattern` — duplicate patterns with different `field`/`action` are legitimate (e.g. the same keyword tagging one field and boosting confidence via a second rule); `TODO:` confirm during backend implementation whether exact-duplicate rules (same `rule_type`+`pattern`+`field`+`action`) should be rejected at `POST /rules` to avoid redundant tagging passes — this plan does not block on it for v1.

## Data Backfill

None. `service/` and its SQLite store do not exist yet (brief CONTEXT_SUMMARY: "Confirmed `service/` does not exist yet"); this is a fresh schema on a fresh database file, not a migration of existing data.

## Migration Strategy

- **Forward**: single `CREATE TABLE` transaction on first service startup (or via a one-shot `service/app/db_init.py` script run before `uvicorn` starts); SQLite DDL is fast and non-blocking for an empty file — no online-migration concerns for v1.
- **Rollback safety**: safe at any point pre-deploy since there is no prior schema or data to lose; post-deploy rollback (dropping tables) discards in-progress jobs/sessions/rules, which is acceptable for a local dev/test tool but should be called out to the user before running it if any `rules.status='approved'` rows exist (those represent real, hand-curated or LLM-approved knowledge the user may not want to lose casually).
- **Lock implications**: SQLite uses file-level locking; a single local dev user with one browser tab at a time means no meaningful write contention is expected. If the background job-execution task and an interactive `PATCH` request race on the same `review_drafts` row, use SQLite's default `SERIALIZABLE`-like behavior (one writer at a time) — no additional application-level locking needed for v1.

## Retention Policy (resolves brief OPEN_QUESTIONS: "TTL/cleanup unspecified")

To avoid unbounded local growth of review-tooling data (jobs run repeatedly during dev/test):

1. **`rules`**: no TTL — this is the reusable, hand/LLM-curated knowledge asset the whole feature exists to build (AC8); rows persist indefinitely regardless of status. Rejected rules are kept for audit/traceability, not auto-deleted.
2. **`jobs` / `review_sessions` / `review_drafts` / `edit_history`**: these are transient per-run scratch state, not domain data, and are purged by the maintenance routine backend.md Task 9 describes:
   - Any `review_sessions.status='approved'` session (and its `review_drafts`/`edit_history`) is purged 24 hours after `approved_at` — long enough for the user to re-download the approve response if their browser tab crashed, short enough to honor "no long-term domain-data retention."
   - Any `jobs` row (and cascading `review_sessions`/`review_drafts`/`edit_history`) that is not approved within 30 days of `created_at` (abandoned uploads, failed jobs, open-but-never-approved sessions) is purged.
   - `TODO:` this 24h/30-day window is a judgment call, not specified by the brief or user — confirm with the human reviewer before implementation locks it in; both numbers are easy to change (single constant in `service/app/cleanup.py`).

## Acceptance Criteria

- AC9a: Migration applies cleanly on a fresh database (no `service/data/review.db` present) — `CREATE TABLE` statements run without error and all five tables plus four indexes exist afterward.
- AC9b: Migration applies cleanly on a clone of "production" data — not applicable for this v1 migration since no prior `service/` database exists to clone; this AC becomes relevant starting with the *next* schema change to this store, which must be tested against a copy of a populated `review.db`.
- AC9c: Rollback (`DROP TABLE` set) restores the prior state of an empty database (no tables) cleanly; rollback after real usage is destructive by design (see Migration Strategy) and is not expected to "restore" anything beyond an empty schema.
- AC9d: `rules.status='approved'` rows are never touched by the retention cleanup routine, regardless of age.
- AC9e: A `review_sessions` row moves from present to absent (with its `review_drafts`/`edit_history`) no earlier than 24 hours after `approved_at`, and an unapproved `jobs` row is purged no earlier than 30 days after `created_at`.

## Out of Scope

- Any table for final `ResolvedPlace` domain data — explicitly forbidden by ADR 0003; the approve endpoint's response is the only durable artifact of a finalized batch, and it lives in the HTTP response, not a table.
- Multi-database/Postgres support — SQLite only, matching the single-user local dev/test framing.
- Automatic/scheduled (cron-based) invocation of the cleanup routine — v1 runs it at service startup and via an optional manual internal endpoint only (backend.md Task 9); true scheduling is left for a future task if this tool sees heavier use.
