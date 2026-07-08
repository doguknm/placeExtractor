# Database — Instagram DM HTML-Export Ingestion + Shared-Post Place Fetching

**Lane**: database
**Tool**: Codex CLI
**Status**: not applicable
**Brief**: ./2026-07-08-summary.md
**Implements before**: backend.md

## Goal

Not applicable — placeExtractor has no database by design. `CLAUDE.md`/`AGENTS.md` hard constraint:
"No database in this repo. Output is the Pydantic contract in `src/place_extractor/models.py`;
storage belongs to host projects (dailyPlacePlanner etc.)." This brief's dedup state
(`seen_links`/`known_places`) is a caller-supplied `run()` **parameter** (AC5), not internal
storage — the user's finalized answer #3 explicitly keeps this constraint intact rather than
reopening it. There is no schema to design, migrate, or roll back for this feature.

Note: the repo does contain an unrelated SQLite-backed `service/app/db.py` (jobs, review_sessions,
review_drafts, edit_history, rules) belonging to a separate prior feature
(`Plans/review-frontend-rules/`, the FastAPI review-tool wrapper). That schema is untouched by this
brief and out of scope here.

## Schema Changes

None.

## Indexes and Constraints

None.

## Data Backfill

None.

## Migration Strategy

Not applicable — no migration required.

## Acceptance Criteria

Not applicable — no database work is in scope for this feature. See `backend.md` AC5 for how
`seen_links`/`known_places` are handled as stateless, caller-owned parameters instead.

## Out of Scope

- Any schema, migration, or persistence layer for `seen_links`/`known_places` inside
  placeExtractor — the brief explicitly keeps this caller-owned (host's own external JSON file, per
  the user's answer).
- Changes to the existing unrelated `service/app` review-tool database.
