# Status — Review-Table List Management (filter/sort/search, include/delete, HTML upload)

**Started**: 2026-07-08
**Last updated**: 2026-07-08

## Lane Status

| Lane | Status | Reviewer | Notes |
|---|---|---|---|
| database | complete | reviewer-backend | `included`/`deleted_at` added to `ReviewDraft`; idempotent `_migrate_review_drafts_columns` in `service/app/db.py`; `SOFT_DELETE_TTL=24h` in `cleanup.py`. 4 new unit tests (fresh-DB columns, migration-on-existing-DB, migration-no-op, TTL sweep). |
| backend | complete | reviewer-backend | `PATCH .../included`, `DELETE .../review/{id}` (idempotent), `POST .../bulk-delete`; `GET .../review` and approve/stats filtered; `/ingest` widened to `.zip/.html/.htm/.md`. 9 new unit tests. |
| frontend | complete | reviewer-frontend | Toolbar (search + Delete Checked Rows), sortable headers, include checkbox + delete-icon columns in `review-table.js`; `api.js`/`upload.js`/`style.css`/`index.html` updated. Verified in a real Chromium browser via Playwright (not just unit tests). |
| tests | complete | — | Extended `test_service_database.py` (+4), `test_service_backend.py` (+9), `test_frontend_e2e.py` (+5, real browser). Full suite: 90 passing, ruff clean. |

## Drift Log

_Append here when any lane discovers the spec is wrong. Do not edit lane files mid-flight._

- 2026-07-08: Lane files created from brief. No drift yet.
- 2026-07-08 — **Scope extension: `/ingest` and the upload UI also accept `.md`**, not just
  `.html`/`.htm` as the brief specified. Reason: the user's real DM export
  (`aysemMessages.md`) turned out to be a Markdown conversion, not the official HTML export —
  a third parser (`InstagramMdParser`) was added to the `instagram-dm-place-extraction` plan for
  it, and the pipeline's existing suffix-dispatch already routes `.md` files correctly. Extending
  `_ACCEPTED_UPLOAD_SUFFIXES` to include `.md` costs nothing extra and lets the service actually
  ingest the file this feature was built to review. AC7/AC8 are satisfied for `.md` the same way
  as `.html`/`.htm` (identical `ReviewDraft` shape, same endpoints, same UI).
- 2026-07-08 — `SOFT_DELETE_TTL = timedelta(hours=24)` (database.md's proposal) implemented as-is;
  no objection raised, treated as confirmed.
- 2026-07-08 — `GET /jobs/{id}/review` implemented per backend.md's default: returns
  `included=false` drafts (visible, unchecked) and omits only soft-deleted ones. Treated as
  confirmed (brief's own recommended default, adopted without pushback).
- 2026-07-08 — No "select all" header checkbox added, per frontend.md's judgment call. Still a
  one-line addition later if wanted (wire a header checkbox to toggle every visible row's
  `included` state).
- 2026-07-08 — `POST /rules/suggest`'s `deleted_at` filter (backend.md Business Logic #7,
  TODO) was **not implemented** — left exactly as specified in OUT_OF_SCOPE ("Rules tab...
  untouched by this feature"). Still an open, low-risk consistency gap if ever revisited.
- 2026-07-08 — `idx_review_drafts_deleted_at` index (database.md's "recommended, not blocking")
  was **not added** — single-user local-scale TTL sweep doesn't need it in practice; can be added
  later without a migration concern (SQLite `CREATE INDEX IF NOT EXISTS` is cheap and safe).

## Completion Notes

- 2026-07-08 — All four lanes implemented in one session (Claude Code, no external handoff).
  Frontend UI changes were verified against a real Chromium browser via `pytest-playwright`
  (the project's actual Playwright dependency) rather than a Playwright MCP tool, which is not
  available in this environment — same substitution the prior feature's Drift Log already
  recorded. New E2E coverage: search filtering, column sort (ascending/descending), include-
  checkbox persistence across a page reload, per-row delete with confirm/cancel, bulk delete
  (checked-only), and both `.html` and `.md` upload acceptance — all driving the real
  `service/static` SPA against a real uvicorn server.

## Open Items

- `SOFT_DELETE_TTL` (24h) is a plain constant in `cleanup.py` if the user ever wants a different
  retention window — no migration needed to change it.
- `POST /rules/suggest` still doesn't filter `deleted_at` (see Drift Log) — low-risk, deferred.
