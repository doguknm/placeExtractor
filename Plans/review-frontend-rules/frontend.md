# Frontend — Review Frontend + Rule-Learning System

**Lane**: frontend
**Tool**: Antigravity (Gemini 3 Pro)
**Status**: not started
**Brief**: ./2026-07-06-summary.md
**Depends on**: ./backend.md (locked API contracts below are pre-agreed; do not invent additional endpoints)

## Goal

Build a vanilla-JS single-page app (no framework, modeled structurally on PEGADocRag's tabbed SPA) that lets a single local user upload an Instagram export, watch the extraction job to completion, review/edit the resulting `ResolvedPlace` records in a spreadsheet-style table, approve the batch, and manage reusable extraction rules (list/approve/reject/manually add/suggest-from-edits) on a dedicated Rules tab.

## User-Facing Changes

- New static SPA served at `service/` root (e.g. `service/static/index.html` + `app.js` + `api.js` + `style.css`), three tabs: **Upload/Status**, **Review**, **Rules**.
- Upload/Status tab: file picker + upload button, then a status panel that polls until the job reaches `succeeded`/`failed`.
- Review tab: editable table of `ResolvedPlace` rows for the current job's review session, an "Approve batch" button, and a "Suggest rules from my edits" button.
- Rules tab: table of rules with status badges (pending/approved/rejected), approve/reject actions per pending row, and a manual "Add rule" form.

## Pages and Components

| Path | Change | Notes |
|---|---|---|
| `service/static/index.html` | new | Tab shell: `<nav>` with 3 tab buttons, 3 `<section>` panels, one visible at a time via a `hidden` attribute toggle (no router library — local single-page tool). |
| `service/static/app.js` | new | Tab-switch logic, module-level state object, wires each panel's controller functions to `api.js` calls. |
| `service/static/api.js` | new | Thin `fetch` wrappers for every endpoint in "API Contracts Consumed" below; no business logic. |
| `service/static/upload.js` | new | Upload form handler, polling loop for `GET /jobs/{id}` (see State Management), renders status text/spinner. |
| `service/static/review-table.js` | new | Renders the hand-rolled `contenteditable` grid from `GET /jobs/{id}/review`, wires cell blur → `PATCH /jobs/{id}/review/{draft_id}`, wires Approve and Suggest-rules buttons. |
| `service/static/rules.js` | new | Renders rules list from `GET /rules`, wires approve/reject buttons and the manual-add form to `POST /rules` and `PATCH /rules/{id}`. |
| `service/static/style.css` | new | Minimal styling: tab nav, table grid, status badges. No CSS framework. |

## API Contracts Consumed

| Endpoint | Method | Request shape | Response shape |
|---|---|---|---|
| `/ingest` | POST | `multipart/form-data`: `file` (Instagram export `.zip`), `city_hint` (optional string field) | `{ "job_id": "<uuid>", "status": "pending" }` |
| `/jobs/{job_id}` | GET | — | `{ "job_id", "status": "pending"\|"running"\|"succeeded"\|"failed", "session_id": "<uuid>"\|null, "error_message": string\|null, "stats": {"messages_parsed", "candidates_extracted", "places_resolved", "resolution_failures"}\|null }` |
| `/jobs/{job_id}/review` | GET | — | `{ "session_id", "drafts": [{"draft_id", "candidate": {"name","city_hint","category_hint","keywords","user_comment","confidence"}, "provider","place_id","resolved_name","address","lat","lng","resolution_confidence"}] }` |
| `/jobs/{job_id}/review/{draft_id}` | PATCH | `{ "field": "<dotted field path, e.g. 'candidate.name' or 'address'>", "value": <string\|number\|null> }` | `{ "draft_id", "updated_field", "new_value" }` on success; `400` with `{"error"}` on invalid field name |
| `/jobs/{job_id}/approve` | POST | — | `{ "contract_version": "1", "places": [ResolvedPlace...], "stats": {...}, "errors": [...] }` — this **is** the final JSON contract handoff; the frontend offers a "Download JSON" action on the response, it is not re-fetchable later |
| `/rules` | GET | query: `?status=pending\|approved\|rejected` (optional) | `{ "rules": [{"id","status","rule_type","pattern","field","action","value","source","rationale","created_at"}] }` |
| `/rules` | POST | `{ "rule_type": "keyword"\|"regex", "pattern", "field", "action", "value" }` | `201` `{"id","status":"approved", ...}` — manual rules are created already-approved (see backend.md rationale); `400` if pattern invalid (e.g. bad regex) |
| `/rules/{rule_id}` | PATCH | `{ "status": "approved"\|"rejected" }` | `{"id","status"}`; `409` if rule is not currently `pending` |
| `/rules/suggest` | POST | `{ "session_id": "<uuid>" }` | `{ "proposed": [{"id","status":"pending","rule_type","pattern","field","action","value","source":"llm_suggested","rationale"}] }` — may be an empty list if no edits were made |

## State Management

No framework/store library. A single module-level `state` object in `app.js`:

```
state = {
  activeTab: "upload",
  jobId: null,
  jobStatus: null,     // mirrors GET /jobs/{id}.status
  sessionId: null,
  drafts: [],          // current in-memory copy of the review table, kept in sync with PATCH responses
  rules: [],
}
```

- `jobId` and `sessionId` are persisted to `localStorage` on assignment so a page refresh mid-poll or mid-review does not lose the user's place; on load, `app.js` checks `localStorage` and re-fetches `GET /jobs/{id}` / `GET /jobs/{id}/review` to rehydrate `state`.
- Polling: `setInterval` at a fixed 2s interval while `jobStatus` is `pending`/`running`; cleared on `succeeded`/`failed`. No SSE/websockets (matches PEGADocRag's polling pattern, per brief default).
- Each table-cell edit optimistically updates `state.drafts` on blur, fires the `PATCH`, and reverts the cell value if the request fails (network error or `400`).
- After a successful `/jobs/{id}/approve`, clear `jobId`/`sessionId`/`drafts` from `state` and `localStorage` — the frontend does not keep a local copy of finalized domain data either (ADR 0003 applies to the whole system, not just the DB).

## Accessibility / Responsive Notes

- Tab nav uses `<button role="tab">` inside `<div role="tablist">`, `aria-selected` toggled on switch, panels get `role="tabpanel"`.
- Job-status text updates inside an `aria-live="polite"` region so screen readers announce `pending → running → succeeded/failed` without focus stealing.
- Editable grid cells are native `<td contenteditable="true">` with `tabindex="0"`; Tab/Shift+Tab must move between cells in reading order (native browser behavior — do not intercept Tab).
- Rule approve/reject buttons and the manual-add form fields all get explicit `aria-label`s including the rule's pattern (e.g. `aria-label="Approve rule: keyword 'vegan'"`).
- This is a single-user local dev/test tool (per brief's OUT_OF_SCOPE — no production hosting, no multi-user), so full responsive/mobile support is not required; the table should horizontal-scroll (`overflow-x: auto` on its wrapper) rather than reflow on narrow viewports.

## Acceptance Criteria

- AC1: User can upload an Instagram export file via the frontend; the service validates it and starts an extraction job. (Upload/Status tab, `POST /ingest`)
- AC2: User can watch job status (pending/running/succeeded/failed) update in the frontend until completion. (2s polling loop against `GET /jobs/{id}`)
- AC3: On completion, user sees `ResolvedPlace` records in a spreadsheet-style table with inline-editable fields (name, category, address, lat/lng, place_id, confidence, etc.). (Review tab, hand-rolled `contenteditable` grid)
- AC4: User can approve the reviewed batch; the frontend receives and offers to download the finalized JSON contract and does not retain a local copy afterward.
- AC5: Rules tab lists rules with status pending/approved/rejected; user can approve or reject each pending rule individually.
- AC6: User can manually add a custom rule via a form on the Rules tab.
- AC7: A "Suggest rules from my edits" button on the Review tab triggers `POST /rules/suggest` and the new pending proposals appear on the Rules tab.

## Out of Scope

- New export-format upload support (WhatsApp/Telegram/HTML) — Instagram `.zip` only.
- Any grid library (ag-Grid, Handsontable, etc.) — hand-rolled `contenteditable` table per brief default (no stated preference, PEGADocRag precedent has no grid library).
- SSE/websocket live updates — simple polling only.
- Multi-user auth/login screens.
- Client-side re-decoding of Instagram mojibake text — the parser fixes this upstream (CLAUDE.md Recurring Problem #1); the frontend only needs a smoke-check that Turkish characters render correctly in the review table, no new decoding logic.
