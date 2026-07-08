# Status — Review Frontend + Rule-Learning System

**Started**: 2026-07-06
**Last updated**: 2026-07-06

## Lane Status

| Lane | Status | Reviewer | Notes |
|---|---|---|---|
| database | completed + reviewed | reviewer-backend | Completed 2026-07-06: ADR 0003 addendum + Step 7 plan update landed; SQLModel SQLite schema/init/rollback and TTL cleanup implemented under `service/`; backend lane should not repeat Task 0. Reviewed 2026-07-06 (Claude): spec-compliant — FK pragma, indexes, CHECKs, rollback order, rules-never-purged all verified by tests. |
| backend | completed + reviewed | reviewer-backend | Completed 2026-07-06: DB-free core tagging + prompt hints added; FastAPI service endpoints implemented for ingest/job/review/approve/rules/suggest/cleanup; tests pass. Reviewed 2026-07-06 (Claude): 3 fixes applied post-review (see Drift Log); 42 tests green, ruff clean. |
| frontend | completed + reviewed | reviewer-frontend | Completed 2026-07-06: Built dark-themed single-page app (index.html, style.css, api.js, app.js, upload.js, review-table.js, rules.js) served at FastAPI root, offering Instagram ingestion, polling status updates, contenteditable review sheet, batch approval downloads, and custom rules management. |
| tests | completed | Claude | Completed 2026-07-06: backend/database AC matrix already covered by lane-delivered pytest suites; added Playwright browser E2E (`tests/e2e/test_frontend_e2e.py`, real uvicorn + real SPA + Chromium, faked pipeline/LLM only) covering AC1–AC7 from the screen, incl. Turkish-text render, edit persistence across reload, rule suggest/approve, download-and-clear, failure banner, invalid-regex form path. Visual verification via screenshots in `Plans/review-frontend-rules/screenshots/`. 48 tests green. |

## Drift Log

_Append here when any lane discovers the spec is wrong. Do not edit lane files mid-flight._

- 2026-07-06: Lane files created from brief. No drift yet.
- 2026-07-06 (review): backend.md Business Logic #7 listed only edited free-text fields for the rule-suggestion prompt; that omits `candidate.keywords` (the add_keyword learning signal) and the source message text/share_title — without which the flagship example ("sup board in post text → beach") is uninferable. `_fenced_review_json` now also fences `candidate.keywords`, `source.text`, `source.share_title` (still inside the untrusted-content delimiter).
- 2026-07-06 (review): `/rules/suggest` no longer 400s the whole request when the LLM emits one malformed proposal — invalid proposals are skipped and reported via a new `skipped` count in the response (`{"proposed": [...], "skipped": n}`). Frontend lane: display `skipped` if nonzero.
- 2026-07-06 (review): rule-suggestion LLM retry now uses exponential backoff (1s/2s/4s), matching backend.md #7 "same retry/error mapping as extraction"; previous implementation retried with no delay.
- 2026-07-06 (review): frontend.md's `GET /jobs/{id}/review` contract does not match the implemented backend. Actual draft shape is `{"id", "candidate_index", "original": <full ResolvedPlace>, "current": <full ResolvedPlace>, "created_at", "updated_at"}` — not the flattened `draft_id`+fields shape in frontend.md's table. The implemented shape is richer (original vs current enables an edited-cell indicator) and is kept; the frontend handoff prompt carries the corrected contract. Also: FastAPI errors use `{"detail": ...}`, not `{"error"}`.
- 2026-07-06 (review): backend now mounts `service/static/` (settings `static_dir`) at `/` with `html=True` when the directory exists — frontend.md assumed the SPA is served from the service root but no lane owned the mount. API routes take precedence over the mount.
- 2026-07-06 (tests lane): frontend bug found and fixed during E2E work — the rules table rendered 9 cells per row (Status badge first) against an 8-column header, shifting every column left. Added the missing `Status` `<th>` and updated placeholder colspans 8→9 (`index.html`, `rules.js`). Verified visually via screenshot.
- 2026-07-06 (tests lane): tests.md named Playwright MCP / TestSprite MCP as tools; neither MCP is available in this environment. Implemented with pytest (already covering the backend/database AC rows) plus `pytest-playwright` + Chromium for browser E2E — same coverage intent, different runner. CI now installs Chromium (`playwright install --with-deps chromium`).

## Open Items

- ADR 0003 amendment approach: in-place addendum (this plan's default) vs. new superseding `docs/adr/0005-review-tooling-storage.md` — needs human confirmation (see `database.md` Task 0 TODO).
- Exact retention TTLs (24h post-approval, 30 days for abandoned jobs) are a Planner judgment call, not brief-specified — confirm with human reviewer before locking into `service/app/cleanup.py` (see `database.md` Retention Policy TODO).
- Whether `POST /rules` should reject exact-duplicate rules (same `rule_type`+`pattern`+`field`+`action`) — deferred, not blocking v1 (see `database.md` Indexes and Constraints TODO).
- Deterministic rule-tagging placement (core `src/place_extractor/tagging.py` vs. service-side post-processing) — brief's recommended option (core, plain-data) was adopted; flagged here in case the human reviewer prefers the alternative.
- Editable-table implementation defaulted to hand-rolled `contenteditable` grid (no grid library) per brief default — confirm no strong preference has emerged since the brief was written.
- Job-status update mechanism defaulted to simple polling (2s interval) per brief default — confirm acceptable before frontend implementation.
