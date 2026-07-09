# Frontend — Review-Table List Management (filter/sort/search, include/delete, HTML upload)

**Lane**: frontend
**Tool**: Antigravity (Gemini 3 Pro)
**Status**: not started
**Brief**: ./2026-07-08-summary.md
**Depends on**: ./backend.md (locked endpoint contracts below are pre-agreed; do not invent additional endpoints)

## Goal

Add client-side filter/sort/search, a dual-purpose per-row include/select checkbox, a per-row delete icon, and a "Delete Checked Rows" bulk action to the existing review table (`service/static/review-table.js`), and widen the upload dropzone/file-input to accept single Instagram `.html`/`.htm` DM export files alongside `.zip`.

## User-Facing Changes

- Review tab (`#panel-review`): a new toolbar row above the table with a search box (filters visible rows by free text) and a "Delete Checked Rows" button (disabled until at least one row is checked).
- Review table: every column header becomes clickable to sort ascending/descending; a new leading "Include" checkbox column (checked = included in export, also the bulk-delete selection target) and a new trailing "Actions" column with a per-row delete icon.
- Unchecking a row's checkbox persists immediately (no separate save step); the row stays visible, just excluded from a future Approve.
- Clicking a row's delete icon, or "Delete Checked Rows" with rows checked, shows a native `confirm()` dialog before soft-deleting; confirmed rows disappear from the table.
- Upload/Status tab: dropzone label, help text, and file-input `accept` attribute now mention `.html`/`.htm` in addition to `.zip`.

## Pages and Components

| Path | Change | Notes |
|---|---|---|
| `service/static/index.html` | edit | Add a `.table-toolbar` div (search input + "Delete Checked Rows" button) inside `.review-card`, above `.table-wrapper`. Add `<th>` "Include" (first) and `<th>` "Actions" (last) to `#review-table`'s `<thead>` — table goes from 10 to 12 columns. Update all `colspan` values on placeholder `<tr>`s from `10` to `12` (the prior feature shipped a similar off-by-one bug on the rules table when a header column was added without updating colspans — see `Plans/review-frontend-rules/status.md` Drift Log; do not repeat it here). Add `data-sort-key` attributes to the 10 existing data-column `<th>`s. Update upload-panel label (`"Instagram Export File (.zip)"` → `"Instagram Export File (.zip or .html)"`), dropzone text, and `<input id="file-input" accept=".zip">` → `accept=".zip,.html,.htm"`. |
| `service/static/review-table.js` | edit | Add search/sort state, a `getFilteredSortedDrafts()` helper used only for rendering (never mutates `state.drafts` order), checkbox `<td>` + delete-icon `<td>` per row, `updateBulkDeleteButtonState()`, click handlers for sortable `<th>`s, the search input's `input` event, the checkbox's `change` event (→ `PATCH .../included`), the delete icon's `click` event (→ `confirm()` → `DELETE`), and the "Delete Checked Rows" button's `click` event (→ `confirm()` → `POST .../bulk-delete`). Keep the existing `handleCellBlur`/`checkIsEdited`/`revertCellUI` contenteditable logic untouched (brief: "no unrelated refactor"). |
| `service/static/api.js` | edit | Add three thin wrappers: `patchReviewIncluded(jobId, draftId, included)`, `deleteReviewDraft(jobId, draftId)`, `bulkDeleteReviewDrafts(jobId, draftIds)`. Reuses the existing `request()` helper and its `{"detail": ...}` error-parsing convention — no new error-handling logic. |
| `service/static/upload.js` | edit | `handleFileSelected`'s validation (`file.name.toLowerCase().endsWith('.zip')`) becomes an `endsWith('.zip') || endsWith('.html') || endsWith('.htm')` check; update the rejection toast text ("Only .zip files are allowed." → "Only .zip, .html, or .htm files are allowed."). No change to the upload/polling logic itself. |
| `service/static/style.css` | edit | Add `.btn-danger`/`.btn-danger:hover` (mirrors the existing `.btn-success`/`.btn-accent` pattern, using the already-defined `--color-danger`/`--color-danger-hover` variables — those variables exist today but no `.btn-danger` class consumes them yet). Add `.table-toolbar` (flex row, `justify-content: space-between`, matches `.panel-header-actions` spacing conventions). Add `.sortable` (cursor: pointer on `<th>`) and a small sort-direction indicator style (e.g. `.sort-asc::after { content: " \25B2"; }` / `.sort-desc::after { content: " \25BC"; }`). |

## API Contracts Consumed

| Endpoint | Method | Request shape | Response shape |
|---|---|---|---|
| `/jobs/{job_id}/review` | GET | — (unchanged) | `{ "session_id", "drafts": [{"id","candidate_index","original","current","included": bool, "deleted_at": string\|null, "created_at","updated_at"}] }` — **new fields**: `included`, `deleted_at`; soft-deleted drafts are never present in this list (server-side filtered). |
| `/jobs/{job_id}/review/{draft_id}/included` | PATCH (new) | `{ "included": bool }` | `{ "draft_id", "included" }`; `409` if the session is already approved |
| `/jobs/{job_id}/review/{draft_id}` | DELETE (new) | — | `{ "draft_id", "deleted_at" }`; idempotent — deleting twice returns the same `deleted_at`, not an error; `409` if the session is already approved |
| `/jobs/{job_id}/review/bulk-delete` | POST (new) | `{ "draft_ids": ["<id>", ...] }` | `{ "deleted_at", "draft_ids": ["<id>", ...] }` — the `draft_ids` in the response are only the ones actually soft-deleted this call (may be a subset of the request if some were already deleted); `400` if the request's `draft_ids` is empty; `409` if the session is already approved |
| `/ingest` | POST (existing, widened) | `multipart/form-data`: `file` (now `.zip`, `.html`, or `.htm`), `city_hint?` | unchanged `{ "job_id", "status": "pending" }`; `400` if the filename doesn't end in one of the three accepted extensions |

All other endpoints (`/jobs/{id}`, `PATCH /jobs/{id}/review/{draft_id}`, `/jobs/{id}/approve`, `/rules*`) are unchanged and out of scope for this lane.

## State Management

No new persisted state. Extends the existing module-level `state` object (`app.js`) only in that `state.drafts[i]` now carries `included`/`deleted_at` fields (already present in the `GET .../review` response, no client-side computation needed).

New **local, non-persisted** UI state, scoped to `review-table.js` (module-level `let` variables, not added to the shared `state` object and not written to `localStorage` — reset on every page reload, matching the brief's "no new pagination/server-side query params" framing: filter/sort is a transient view concern, not durable review state):

```
let searchQuery = '';                 // free-text filter, matched case-insensitively
let sortColumn = null;                // one of the 10 existing column paths, or null (unsorted / insertion order)
let sortDirection = 'asc';            // 'asc' | 'desc'
```

- `renderReviewTable()` is extended to compute a filtered+sorted **view** of `state.drafts` for display only; `state.drafts` itself is never reordered or filtered in place, so approve/edit/delete logic (which already operates by `draft.id` lookup, not array position) is unaffected.
- Checkbox toggle: optimistic update of `draft.included` in `state.drafts` + immediate visual state, `PATCH .../included` fired in the background; on failure, revert the checkbox and `draft.included`, show a danger toast — same optimistic-update-with-rollback shape already used by `handleCellBlur` for cell edits.
- Delete icon / bulk delete: after `confirm()` returns true, optimistically remove the affected draft(s) from `state.drafts` and re-render; call `DELETE`/`POST .../bulk-delete`; on failure, re-insert the removed draft(s) (keep a small backup array before removing) and re-render, plus a danger toast. On `confirm()` cancel, do nothing (no request fired).
- "Delete Checked Rows" button's `disabled` state is recalculated in `updateButtonsState()` (already called after every render and after every checkbox toggle) alongside the existing `suggestRulesButton.disabled` logic — disabled when zero drafts currently have `included === true`.

## Accessibility / Responsive Notes

- Sortable `<th>`s get `role="button"`, `tabindex="0"`, and an `aria-sort` attribute (`"ascending"`/`"descending"`/`"none"`) kept in sync with `sortColumn`/`sortDirection`; both `click` and `keydown` (Enter/Space) trigger the sort, matching the existing app's native-first accessibility approach (no keyboard-trap, no custom focus management beyond what's needed).
- The search input gets a visible-but-styled `<label>` (or `.sr-only` label + placeholder, consistent with `#rules-filter-select`'s existing `<label for="rules-filter-select" class="sr-only">` pattern) — do not rely on placeholder text alone as the only label.
- Per-row checkbox gets an `aria-label` including the row's current name (e.g. `aria-label="Include Walter's Coffee Roastery in export"`), matching the existing `rules.js` convention of building `aria-label`s from row content (`Approve rule: keyword 'sup board'`).
- Per-row delete icon/button gets `aria-label="Delete row: <name>"`; the "Delete Checked Rows" button gets a static `aria-label="Delete checked rows"` plus its native `disabled` attribute (already screen-reader-announced).
- `confirm()` is the native browser dialog — already accessible (focus-trapped, keyboard-dismissible) with no additional work needed; do not build a custom modal to replace it (Simplicity First — brief does not ask for custom modal styling).
- Table still horizontal-scrolls via the existing `.table-wrapper { overflow-x: auto }`; two new columns (checkbox + actions) narrow the available width for existing columns slightly but do not require new responsive breakpoints (this remains a single-user local dev/test tool per prior lane's precedent).

## Acceptance Criteria

- AC-F1 (brief AC1): A search input filters the rendered rows by matching free text against name, category hint, keywords, user comment, resolved name, address, and place ID (case-insensitive substring match); clicking any of the 10 data-column headers sorts the currently-filtered rows ascending, clicking the same header again reverses to descending, clicking a different header resets to ascending on the new column. All of this happens without any additional network request (client-side over `state.drafts`).
- AC-F2 (brief AC2): Every row renders a checkbox, checked by default (`draft.included !== false`); unchecking it fires `PATCH .../included` with `included: false` and the row remains visible but visually unchecked; a page reload (re-fetch of `GET .../review`) preserves the persisted checked/unchecked state.
- AC-F3 (brief AC3): Clicking a row's delete icon shows a `confirm()` dialog; confirming calls `DELETE .../review/{draft_id}` and the row disappears from the table; cancelling the dialog leaves the row untouched and fires no request.
- AC-F4 (brief AC4): The "Delete Checked Rows" button is disabled with zero checked rows and enabled with at least one; clicking it (with confirmation) calls `POST .../bulk-delete` with the ids of every currently-checked row and removes exactly those rows from the table; unchecked rows are never included in the bulk-delete request body.
- AC-F5 (brief AC7): The upload dropzone and file input accept `.zip`, `.html`, and `.htm` files; selecting any other extension shows the existing rejection-toast pattern (updated message text) and does not proceed to upload.
- AC-F6 (brief AC8): The new filter/sort/search/checkbox/delete UI applies identically to rows regardless of whether the underlying job was ingested from a `.zip` or a `.html`/`.htm` file — no frontend code branches on ingestion source (the frontend has no visibility into it beyond the original upload; `review_drafts` rows are shape-identical either way per backend.md).

## Out of Scope

- Any "select all" / "deselect all" header checkbox — the brief explicitly leaves this as a Planner judgment call under Simplicity First ("only add if it doesn't meaningfully increase surface area"). This plan's judgment: **do not add it** for the initial implementation — a single dual-purpose checkbox column plus a bulk-delete button is already the full scope requested, and a header select-all toggle adds a second interaction model (select-all-then-uncheck-some vs. click-each) worth deferring until a human confirms it's wanted. `TODO:` flag for confirmation if the human reviewer wants it added — it is a small, additive, non-breaking change if requested later (a single header `<input type="checkbox">` wired to toggle every visible row's `included` state and re-render).
- Any server-side pagination, filtering, or search — everything in this lane operates on the already-fully-loaded `state.drafts` array (brief OUT_OF_SCOPE).
- A "trash"/undo UI for soft-deleted rows — once a row is deleted from the visible table, there is no frontend affordance to view or restore it (brief OUT_OF_SCOPE).
- Any grid library — hand-rolled `<table>`/`<td>` DOM manipulation only, consistent with the existing `contenteditable` grid's precedent (brief DEPENDENCIES: "no grid library").
- Rules tab changes — untouched by this feature (brief OUT_OF_SCOPE).
- Persisting `searchQuery`/`sortColumn`/`sortDirection` across page reloads — intentionally transient view state, not written to `localStorage`.
