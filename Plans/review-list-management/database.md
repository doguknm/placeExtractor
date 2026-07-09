# Database — Review-Table List Management (filter/sort/search, include/delete, HTML upload)

**Lane**: database
**Tool**: Codex CLI
**Status**: not started
**Brief**: ./2026-07-08-summary.md
**Implements before**: backend.md

## Goal

Add two review-tooling metadata columns (`included`, `deleted_at`) to the existing `review_drafts` table so the service can track per-draft export-inclusion and soft-delete state, and extend the existing TTL-purge routine to hard-purge soft-deleted rows. No new tables, no new ADR.

## ADR 0003 compliance (explicit statement, no new ADR needed)

ADR 0003's 2026-07-06 addendum already scopes `service/`'s SQLite store to "review-tooling data" including "pending-review drafts." `included` and `deleted_at` are workflow metadata about a draft's review state (whether it is checked for export, whether the reviewer discarded it) — not new domain-data fields on `ResolvedPlace`, and not a new kind of row. They live on the existing `review_drafts` table, which is already inside the addendum's granted scope. **This lane does not touch `docs/adr/0003-host-owned-storage.md` and does not require a new ADR.** CLAUDE.md's "no database in this repo" hard constraint remains satisfied only because of that existing addendum — this plan relies on it, does not extend it.

## Current file layout (correction to brief wording)

The brief's RECOMMENDED_APPROACH mentions `service/app/db_init.py` — no such file exists. Schema init lives in `service/app/db.py` (`init_review_schema(engine)`, currently `SQLModel.metadata.create_all(engine)`). This plan's migration work goes in `service/app/db.py` and `service/app/models.py`; no new file is created.

## Schema Changes

```sql
-- forward
-- (a) SQLModel.metadata.create_all(engine) already creates review_drafts with these
--     columns for any brand-new database, once ReviewDraft (models.py) declares them.
-- (b) For an EXISTING review_drafts table (a database that already ran the
--     pre-feature schema), create_all() does NOT alter existing tables — SQLite
--     needs an explicit additive migration:

ALTER TABLE review_drafts ADD COLUMN included INTEGER NOT NULL DEFAULT 1;
ALTER TABLE review_drafts ADD COLUMN deleted_at TEXT;

-- rollback
-- SQLite >= 3.35.0 (bundled with the project's Python 3.11+/3.13 runtime — verify
-- via `python -c "import sqlite3; print(sqlite3.sqlite_version)"` before relying on this):
ALTER TABLE review_drafts DROP COLUMN included;
ALTER TABLE review_drafts DROP COLUMN deleted_at;

-- Fallback rebuild if DROP COLUMN is unavailable (older SQLite):
-- CREATE TABLE review_drafts_new (id TEXT PRIMARY KEY, session_id TEXT NOT NULL
--   REFERENCES review_sessions(id), candidate_index INTEGER NOT NULL,
--   original_json TEXT NOT NULL, current_json TEXT NOT NULL, created_at TEXT NOT NULL,
--   updated_at TEXT NOT NULL);
-- INSERT INTO review_drafts_new SELECT id, session_id, candidate_index, original_json,
--   current_json, created_at, updated_at FROM review_drafts;
-- DROP TABLE review_drafts;
-- ALTER TABLE review_drafts_new RENAME TO review_drafts;
-- CREATE INDEX idx_review_drafts_session ON review_drafts(session_id);
```

### Model change (`service/app/models.py`)

```python
class ReviewDraft(SQLModel, table=True):
    __tablename__ = "review_drafts"
    __table_args__ = (Index("idx_review_drafts_session", "session_id"),)

    id: str = Field(primary_key=True)
    session_id: str = Field(foreign_key="review_sessions.id")
    candidate_index: int
    original_json: str
    current_json: str
    included: bool = Field(default=True, nullable=False)
    deleted_at: str | None = Field(default=None, nullable=True)
    created_at: str
    updated_at: str
    ...
```

`deleted_at` follows the existing string-ISO8601 convention used by `created_at`/`updated_at`/`approved_at`/`decided_at` (all populated via `cleanup.utc_now_iso()`), not a native SQLite datetime type — matches every other timestamp column in this schema.

### Migration function (`service/app/db.py`)

Add a `migrate_review_schema(engine)` step, called from `init_review_schema(engine)` right after `SQLModel.metadata.create_all(engine)`:

```python
def init_review_schema(engine: Engine) -> None:
    SQLModel.metadata.create_all(engine)
    _migrate_review_drafts_columns(engine)

def _migrate_review_drafts_columns(engine: Engine) -> None:
    """Additive, idempotent: adds included/deleted_at to a pre-existing review_drafts
    table. No-op on a fresh database (create_all already included these columns)."""
    inspector = inspect(engine)
    if "review_drafts" not in inspector.get_table_names():
        return
    existing = {col["name"] for col in inspector.get_columns("review_drafts")}
    with engine.begin() as connection:
        if "included" not in existing:
            connection.execute(text(
                "ALTER TABLE review_drafts ADD COLUMN included INTEGER NOT NULL DEFAULT 1"
            ))
        if "deleted_at" not in existing:
            connection.execute(text("ALTER TABLE review_drafts ADD COLUMN deleted_at TEXT"))
```

Guarding on `PRAGMA table_info` (via `inspector.get_columns`) before each `ALTER TABLE` makes this safe to run on every service startup (matches the existing pattern: `init_review_schema` already runs unconditionally in `create_app`'s `lifespan`).

`drop_review_schema` (`service/app/db.py`) needs no change — it drops whole tables, and dropping `review_drafts` removes the new columns along with it.

## Indexes and Constraints

- Existing `idx_review_drafts_session` is unchanged and still covers the per-session read in `GET /jobs/{id}/review`.
- Recommended (not blocking): `CREATE INDEX idx_review_drafts_deleted_at ON review_drafts(deleted_at);` to support the new TTL sweep's global scan for soft-deleted rows past cutoff (unlike the existing session/job TTL sweeps, the soft-delete sweep is not scoped to one session). Given this tool's single-user/local-dev scale (per ADR 0003 addendum framing), this is a nice-to-have, not a correctness requirement — add via `Index("idx_review_drafts_deleted_at", "deleted_at")` in `__table_args__` if the backend lane wants it; `SQLModel.metadata.create_all` will create it on fresh databases, and the same additive-migration pattern above (`CREATE INDEX IF NOT EXISTS ...`) covers pre-existing databases.
- No new `CheckConstraint` needed: `included` is a plain boolean (stored as SQLite `INTEGER` 0/1 via SQLAlchemy's `Boolean` type mapping, same as every other typed column in this schema), `deleted_at` is a nullable ISO8601 string like its sibling timestamp columns.

## Data Backfill

Existing rows in a pre-feature `review_drafts` table (i.e. a `review.db` file that already has jobs/sessions/drafts from before this feature shipped) are backfilled automatically by the `ALTER TABLE ... DEFAULT 1` statement: SQLite populates the new `included` column with `1` (true) and `deleted_at` with `NULL` for every existing row at ALTER time. This is the correct default — every draft that existed before soft-delete/include existed is, by definition, "included and not deleted." No separate backfill script or data migration is needed beyond the `ALTER TABLE` statements themselves.

## Migration Strategy

- **Forward**: two additive `ALTER TABLE ... ADD COLUMN` statements, guarded by a `PRAGMA table_info`/inspector column check so re-running `init_review_schema` (e.g. on every service restart) is a no-op after the first successful run. SQLite performs `ADD COLUMN` with a constant `DEFAULT` as a fast, metadata-only operation (no full table rewrite) — safe even if `review_drafts` already has many rows from prior dev/test sessions.
- **Rollback safety**: safe pre-deploy (no rows use the new columns yet). Post-deploy rollback (`DROP COLUMN`) is destructive in a specific way: any row currently soft-deleted (`deleted_at` set) or excluded (`included=false`) loses that state permanently — dropping the column does not "undo" the delete/exclude, it erases the record of it, and if the columns are later re-added, those rows come back as `included=true`/`deleted_at=NULL` (effectively un-deleting/un-excluding them). Call this out to a human reviewer before running rollback against a database with real soft-deleted rows.
- **Lock implications**: SQLite uses file-level locking; this remains a single local dev/test user with one browser tab, matching the precedent set in `Plans/review-frontend-rules/database.md`. `ALTER TABLE ADD COLUMN` briefly takes a write lock on the whole database file, consistent with every other write in this store; no concurrent-writer contention is expected in practice.

## Acceptance Criteria

- AC-D1: Migration applies cleanly on a fresh database (no `service/data/review.db` present) — `SQLModel.metadata.create_all` creates `review_drafts` with `included`/`deleted_at` already present; `_migrate_review_drafts_columns` is a no-op since the columns already exist.
- AC-D2: Migration applies cleanly on a clone of a pre-feature `review.db` (one that already has `jobs`/`review_sessions`/`review_drafts` rows from before this feature) — `_migrate_review_drafts_columns` adds both columns via `ALTER TABLE`, every pre-existing draft row ends up with `included=1`, `deleted_at=NULL`, and no existing row's `original_json`/`current_json`/`candidate_index` is altered.
- AC-D3: Rollback (`DROP COLUMN included`, `DROP COLUMN deleted_at`) restores the prior five-column `review_drafts` shape on an empty or fresh database; running rollback against a database with soft-deleted rows is destructive as documented above (not silently reversible).
- AC-D4 (brief AC6 — TTL sweep, database-lane contribution): a `SOFT_DELETE_TTL` constant is added to `service/app/cleanup.py` alongside the existing `APPROVED_SESSION_TTL`/`ABANDONED_JOB_TTL` constants; a `ReviewDraft` row with `deleted_at` set and older than the cutoff is eligible for hard purge (see backend.md for the sweep logic itself — this AC covers only that the column/constant exist and are queryable by the sweep).

### Proposed `SOFT_DELETE_TTL` default — needs human confirmation

`TODO:` no value is specified by the user or brief (brief OPEN_QUESTIONS explicitly flags this). Proposed default: **`SOFT_DELETE_TTL = timedelta(hours=24)`**, matching the existing `APPROVED_SESSION_TTL` scale (24h grace period after a destructive-but-recoverable action, long enough to notice and complain, short enough to honor "not retained as permanent storage" from the ADR 0003 addendum). This is a single constant in `service/app/cleanup.py`, trivially adjustable — flag for confirmation before backend.md locks it in, exactly as `Plans/review-frontend-rules/database.md` did for its own TTLs.

## Out of Scope

- Any new table — `included`/`deleted_at` are columns on the existing `review_drafts` table only.
- A "trash" or undo/restore data model — soft delete exists for TTL-purge safety, not to support browsing/restoring deleted rows (brief OUT_OF_SCOPE).
- Changing `edit_history`'s schema or semantics — inclusion/deletion toggles are not `ResolvedPlace` field edits and are not recorded there (see backend.md Business Logic).
- Any change to `jobs`, `review_sessions`, or `rules` tables — untouched by this feature.
