# Backend — Review-Table List Management (filter/sort/search, include/delete, HTML upload)

**Lane**: backend
**Tool**: Codex CLI
**Status**: not started
**Brief**: ./2026-07-08-summary.md
**Depends on**: ./database.md (`included`/`deleted_at` columns on `review_drafts`, and the migration that adds them, must be implemented and reviewed first)

## Goal

Add three new `service/app/main.py` endpoints (toggle-included, single soft-delete, bulk soft-delete) backed by the new `review_drafts` columns; update `GET /jobs/{id}/review`, `POST /jobs/{id}/approve`, and the stats helpers to filter on those columns; extend `service/app/cleanup.py`'s TTL sweep to hard-purge soft-deleted drafts; and loosen `/ingest`'s filename check to accept `.html`/`.htm` alongside `.zip`.

## Endpoints

All new/changed endpoints live in `service/app/main.py`, no auth (unchanged single-user local dev/test tool, per existing convention — see Auth and Permissions).

| Method | Path | Auth | Request shape | Response shape | Status codes |
|---|---|---|---|---|---|
| POST | `/ingest` (existing, filename check loosened) | none | `multipart/form-data`: `file`, `city_hint?` | `{"job_id","status":"pending"}` | 201; 400 filename does not end in `.zip`/`.html`/`.htm`; 413 file exceeds size cap |
| GET | `/jobs/{job_id}/review` (existing, filter added) | none | — | `{"session_id","drafts":[...]}` — each draft now also carries `"included"` (bool) and `"deleted_at"` (string\|null); soft-deleted drafts (`deleted_at` not null) are omitted entirely | 200; 404 unknown job/session; 409 job not yet `succeeded` |
| PATCH | `/jobs/{job_id}/review/{draft_id}` (existing, unchanged) | none | `{"field","value"}` | `{"draft_id","updated_field","new_value"}` | 200; 400 unknown/non-editable field; 404 unknown draft; 409 session already approved |
| PATCH | `/jobs/{job_id}/review/{draft_id}/included` (new) | none | `{"included": bool}` | `{"draft_id","included"}` | 200; 404 unknown job/draft; 409 session already approved |
| DELETE | `/jobs/{job_id}/review/{draft_id}` (new) | none | — | `{"draft_id","deleted_at"}` | 200 (idempotent — re-deleting an already-deleted draft returns its existing `deleted_at` unchanged, no error); 404 unknown job/draft; 409 session already approved |
| POST | `/jobs/{job_id}/review/bulk-delete` (new) | none | `{"draft_ids": [str, ...]}` | `{"deleted_at","draft_ids": [...ids actually soft-deleted this call]}` | 200; 400 empty `draft_ids` list; 404 unknown job; 409 session already approved |
| POST | `/jobs/{job_id}/approve` (existing, filter added) | none | — | `ExtractionResult` JSON, built only from drafts where `included=true` and `deleted_at IS NULL` | 200; 404 unknown job/session; 409 already approved |

## Business Logic

1. **Upload validation (brief AC7)**: `filename.lower().endswith((".zip", ".html", ".htm"))` replaces the current `.zip`-only check in `POST /ingest`. Error message updated to `"Only .zip Instagram exports or single .html/.htm DM export files are accepted."`. No change to the size-cap logic (`service_max_upload_mb`) or to `_save_upload` — it already derives its temp-file suffix from `file.filename`, so `.html`/`.htm` uploads already land on disk with the correct suffix for `pipeline.run`'s `_parser_for()` suffix dispatch. No core-package change (confirmed by the brief's CONTEXT_SUMMARY: `pipeline.run` already dispatches `.html`/`.htm` → `InstagramHtmlParser`).
2. **Toggle included**: `PATCH /jobs/{id}/review/{draft_id}/included` loads the draft (404 if missing, or if its session's `job_id` doesn't match the path), checks the parent `review_sessions.status != "approved"` (409 otherwise, matching the existing `patch_review` guard), sets `draft.included = request.included`, `draft.updated_at = utc_now_iso()`, commits. **No `EditHistory` row is written** — `edit_history` tracks edits to `ResolvedPlace`/`PlaceCandidate` field values (the domain-data JSON blob), not review-workflow metadata; `included` is not part of `current_json` and is never inspected by `ResolvedPlace.model_validate`.
3. **Single soft-delete (brief AC3)**: `DELETE /jobs/{id}/review/{draft_id}` applies the same job/session/approved-guard lookup as #2. If `draft.deleted_at` is already set, return the existing value unchanged (200, idempotent no-op — deleting twice is not an error, matching how a UI double-click or a stale-tab retry should behave). Otherwise set `draft.deleted_at = utc_now_iso()`, `draft.updated_at = utc_now_iso()`, commit. Deletion is unconditional on `included` — a soft-deleted row is excluded from review/approve regardless of its `included` value (brief AC3: "regardless of its included value").
4. **Bulk soft-delete (brief AC4)**: `POST /jobs/{id}/review/bulk-delete` validates `draft_ids` is non-empty (400 otherwise). For each id: if it does not belong to a `review_drafts` row in this job's session, or is already soft-deleted, silently skip it (no error) — the response's `draft_ids` list reports only the ids actually changed this call, so the frontend can reconcile its optimistic UI update against the real result. Rows not currently `included` are still deletable by this endpoint if their id is passed (the frontend is expected to only pass checked/included ids per AC4, but the endpoint itself does not special-case `included` — it soft-deletes whatever valid, not-yet-deleted ids it's given). Session-approved guard (409) applies to the whole call.
5. **`GET /jobs/{id}/review` filtering (brief AC5, resolves brief OPEN_QUESTIONS #2)**: add `.where(ReviewDraft.deleted_at == None)` to the existing query. **Rows with `included=false` are still returned** (not filtered out) — the frontend needs them to render a visibly-unchecked-but-present row (brief OPEN_QUESTIONS default, adopted as-is: "return them, just not deleted rows"). `_draft_response` gains `"included": draft.included` and `"deleted_at": draft.deleted_at` fields.
6. **`_places_for_session` filtering (brief AC2/AC5)**: add `.where(ReviewDraft.included == True, ReviewDraft.deleted_at == None)` to the existing query. This is the single choke point already used by both `approve_job` and `_stats_for_session`, so both automatically become "included, non-deleted only" — directly resolves the brief's KEY_CONSTRAINTS note that `_stats_for_places` would otherwise overcount once exclude/delete exist.
7. **Rule-suggestion consistency (inferred, not explicitly requested — flagged for confirmation)**: `POST /rules/suggest`'s existing query (`ReviewDraft.session_id == ..., original_json != current_json`) does not currently filter on `deleted_at`/`included`. `TODO:` for consistency with #5/#6, add `ReviewDraft.deleted_at == None` to that query too, so a soft-deleted row's edits never drive a future extraction rule suggestion. This is a one-line, low-risk addition, but it is not called for anywhere in the brief's ACCEPTANCE_CRITERIA or RECOMMENDED_APPROACH (brief OUT_OF_SCOPE explicitly says the Rules tab is "untouched by this feature") — confirm with the human reviewer before implementing; if declined, leave `/rules/suggest` exactly as-is and note the inconsistency in the Drift Log instead.
8. **TTL purge extension (brief AC6)**: extend `service/app/cleanup.py`'s `purge_expired_review_tooling_rows` with a new sweep, mirroring the existing `_delete_session_tree` per-draft loop: select every `ReviewDraft` where `deleted_at IS NOT NULL AND deleted_at <= (now - SOFT_DELETE_TTL)`, delete its `EditHistory` rows, then delete the draft row itself — **do not** delete the parent `review_session`/`job` (that remains governed by the existing, separate `APPROVED_SESSION_TTL`/`ABANDONED_JOB_TTL` sweeps, per the brief's KEY_CONSTRAINTS: "the two must not be conflated"). This sweep is independent of and runs alongside (not instead of) the two existing sweeps, in the same function, same call sites (service startup + `POST /internal/cleanup`).
9. **`ExtractionResult`/stats contract unchanged**: no change to `ExtractionResult`'s Pydantic shape, `RunStats` fields, or the response body of `POST /jobs/{id}/approve` beyond which rows feed into it (brief OUT_OF_SCOPE: "Any change to the ExtractionResult/ResolvedPlace Pydantic contract shape").

## Schema Dependencies

- `review_drafts.included` (new, database.md) — export-inclusion flag, default `true`.
- `review_drafts.deleted_at` (new, database.md) — soft-delete marker, `NULL` = active.
- `review_drafts.id`, `.session_id`, `.candidate_index`, `.original_json`, `.current_json`, `.created_at`, `.updated_at` (existing, unchanged).
- `review_sessions.id`, `.job_id`, `.status` (existing — approved-session guard reused by all three new endpoints).
- `jobs.id` (existing — path-to-session ownership check, same pattern as the existing `patch_review`).

## Auth and Permissions

None — unchanged from the existing service (single-user local dev/test tool, brief OUT_OF_SCOPE: no auth/permissions work in this feature). All three new endpoints follow the exact same no-auth, localhost-only posture as every other endpoint in `main.py`.

## Acceptance Criteria

- AC-B1 (brief AC2): `PATCH /jobs/{id}/review/{draft_id}/included` persists `included`; `POST /jobs/{id}/approve` and its stats only include drafts where `included=true` and `deleted_at IS NULL`.
- AC-B2 (brief AC3): `DELETE /jobs/{id}/review/{draft_id}` sets `deleted_at`; the row is excluded from `GET .../review` and from approve/stats regardless of its `included` value; re-deleting is idempotent (200, not an error).
- AC-B3 (brief AC4): `POST /jobs/{id}/review/bulk-delete` soft-deletes exactly the valid, not-yet-deleted ids in its request body in one transaction/commit, leaving all other rows (including other checked-but-not-listed rows) untouched, and reports which ids it actually changed.
- AC-B4 (brief AC5): `GET /jobs/{id}/review` omits soft-deleted drafts but still returns `included=false` drafts (visibly unchecked, not hidden); `POST /jobs/{id}/approve`'s output and `_stats_for_session`/`_stats_for_places` reflect only included, non-deleted drafts.
- AC-B5 (brief AC6): the TTL sweep in `cleanup.py` hard-deletes a soft-deleted `ReviewDraft` (and its `EditHistory` rows) once `deleted_at` is older than `SOFT_DELETE_TTL` (see database.md for the proposed default and its confirm-before-lock TODO), without touching its parent `review_sessions`/`jobs` row or any other draft in the same session.
- AC-B6 (brief AC7): `POST /ingest` accepts `.zip`, `.html`, and `.htm` filenames (case-insensitive) and rejects anything else with 400, unchanged size-cap (413) behavior.
- AC-B7 (brief AC8, backend contribution): nothing in `main.py` branches on how a job's export was ingested (`.zip` vs `.html`/`.htm`) — a `.html`-sourced job's `review_drafts` rows are created via the exact same `_execute_job` code path and have the identical shape as `.zip`-sourced rows, so every filter/sort/search/include/delete endpoint behaves identically regardless of ingestion source.

## Out of Scope

- Any server-side pagination, filtering, or search query parameters on `GET /jobs/{id}/review` — filter/sort/search stays entirely client-side over the full draft list (brief OUT_OF_SCOPE).
- An "undelete"/restore endpoint — soft delete exists for TTL-purge safety, not a recoverable trash feature (brief OUT_OF_SCOPE).
- Any change to `POST /rules`, `PATCH /rules/{id}`, or the shape of rule objects — untouched except for the one-line `TODO` filter noted in Business Logic #7, which is explicitly flagged for separate confirmation.
- Full Instagram HTML export-directory ingestion (`messages/inbox/**` globbing) — only single hand-picked `.html`/`.htm` files, matching `InstagramHtmlParser`'s existing single-file contract (brief OUT_OF_SCOPE).
- Any change to `ExtractionResult`/`ResolvedPlace`'s Pydantic contract shape (brief OUT_OF_SCOPE).
