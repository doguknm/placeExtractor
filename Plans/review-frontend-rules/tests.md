# Tests — Review Frontend + Rule-Learning System

**Lane**: tests
**Tools**: Playwright MCP (unit / integration), TestSprite MCP (E2E)
**Status**: not started
**Brief**: ./2026-07-06-summary.md

## Test Plan by Acceptance Criterion

| AC | Lane | Tier | Tool | Description |
|---|---|---|---|---|
| AC1 | frontend | E2E | TestSprite | Upload a fixture `.zip` via the Upload tab; verify a job appears with `status="pending"` and the UI transitions off the upload form. |
| AC1 | backend | integration | Playwright MCP | `POST /ingest` with a fixture export returns 201 + `job_id`; non-`.zip` file returns 400; oversized file returns 413. |
| AC1 | database | unit | Playwright MCP | After `POST /ingest`, a `jobs` row exists with `status="pending"` and correct `export_filename`/`city_hint`. |
| AC2 | frontend | E2E | TestSprite | Status panel polls and visibly updates through `pending → running → succeeded` (mocked backend timing) without requiring a page refresh. |
| AC2 | backend | integration | Playwright MCP | With a mocked LLM/Places pipeline, `GET /jobs/{id}` reflects each status transition in order; a forced pipeline exception yields `status="failed"` with a non-empty `error_message` and the process does not crash (subsequent requests still succeed). |
| AC3 | frontend | E2E | TestSprite | On a succeeded job, the Review tab renders one row per resolved place; editing a cell (e.g. `address`) and blurring persists the value (visible on tab switch away and back). |
| AC3 | backend | integration | Playwright MCP | `GET /jobs/{id}/review` returns all editable fields per draft; `PATCH .../review/{draft_id}` with a known field updates `current_json` and appends an `edit_history` row; an unknown field name returns 400. |
| AC3 | database | unit | Playwright MCP | After a `PATCH`, `review_drafts.current_json` reflects the new value while `original_json` is unchanged, and exactly one new `edit_history` row exists with correct `old_value`/`new_value`. |
| AC4 | frontend | E2E | TestSprite | Clicking "Approve batch" shows the finalized JSON / download affordance, and the Review tab no longer shows the approved session on next load (local state cleared). |
| AC4 | backend | integration | Playwright MCP | `POST /jobs/{id}/approve` returns a schema-valid `ExtractionResult` (`contract_version`, `places`, `stats`, `errors`) built from edited draft values, not the original LLM output; a second call to approve the same session returns 409. |
| AC4 | database | unit | Playwright MCP | No domain-data table (`ResolvedPlace`-shaped, keyed for long-term query) exists anywhere in `review.db`'s schema; `review_sessions.status` becomes `approved` with `approved_at` set. |
| AC5 | frontend | E2E | TestSprite | Rules tab lists a pending rule; clicking Approve/Reject updates its status badge without a full page reload. |
| AC5 | backend | integration | Playwright MCP | `GET /rules?status=pending` filters correctly; `PATCH /rules/{id}` transitions `pending → approved` and `pending → rejected`; a second `PATCH` on an already-decided rule returns 409. |
| AC6 | frontend | E2E | TestSprite | Manual "Add rule" form submission (valid keyword rule) appears immediately in the Rules list with an "approved" badge, no separate approval step needed. |
| AC6 | backend | integration | Playwright MCP | `POST /rules` with a valid keyword rule returns 201 with `status="approved"`, `source="manual"`; an invalid regex pattern returns 400 with a compile-error message. |
| AC7 | frontend | E2E | TestSprite | After editing at least one review-table cell, clicking "Suggest rules from my edits" adds new pending rule(s) visible on the Rules tab (mocked LLM response). |
| AC7 | backend | integration | Playwright MCP | `POST /rules/suggest` with a session containing edited drafts calls the LLM client exactly once per session (not per draft), the prompt sent to the mocked client contains the untrusted-content delimiter around edited free-text fields, and returned proposals are inserted as `status="pending"`, `source="llm_suggested"`. |
| AC8 | backend | unit | Playwright MCP | `place_extractor.tagging.apply_rules` correctly tags/boosts `PlaceCandidate`s matching keyword and regex rules and leaves non-matching candidates untouched; `build_rule_hints` renders a non-empty hint block for a non-empty rule list and `""` for an empty list. |
| AC8 | backend | integration | Playwright MCP | `pipeline.run(export_path, rules=[...])` (mocked LLM/Places) produces `ResolvedPlace`s reflecting deterministic tagging, and the mocked LLM client receives a system prompt containing the rule hint text; `pipeline.run(export_path, rules=None)` output is byte-identical to pre-feature behavior on the same fixture. |
| AC9 | database | unit | Playwright MCP | Retention routine purges an approved session's rows only after the 24h window and an abandoned job's rows only after the 30-day window (simulate via injected timestamps); `rules` rows of any age/status are never touched by the routine. |

## TestSprite PRD Summary

**Feature**: placeExtractor Review Frontend + Rule-Learning System — a local, single-user vanilla-JS SPA served by the `service/` FastAPI wrapper. **Primary flow**: user opens the Upload tab, selects a valid Instagram export `.zip` fixture (e.g. `tests/fixtures/inbox/.../message_1.json` packaged as a zip, containing Turkish-language messages to smoke-check mojibake handling per CLAUDE.md Recurring Problem #1), submits it, and watches the status panel poll from `pending` through `running` to `succeeded` (target under ~10s against a mocked/stubbed backend in the test environment). The user then switches to the Review tab, sees a table of resolved places, edits at least one cell (e.g. corrects a misspelled `resolved_name` or fills in a blank `category_hint`), confirms the edit persists, then either (a) clicks "Suggest rules from my edits" and confirms one or more pending rules appear on the Rules tab, or (b) clicks "Approve batch" and confirms a finalized JSON result / download affordance appears and the review session is no longer active on return to the tab. Separately, on the Rules tab, the user manually adds a custom keyword rule via a form (**valid** example: `rule_type=keyword, pattern="vegan", field="keywords", action="add_keyword", value="vegan-friendly"` — expected: appears immediately with an `approved` badge) and attempts an invalid one (**invalid** example: `rule_type=regex, pattern="([unclosed"` — expected: form shows a validation error and no new row is added), and approves/rejects an existing pending rule, expecting its status badge to update in place. All flows are single-user with no login; failure paths (invalid file type, oversized upload, unknown job id, already-approved session, non-pending rule transition) should surface a visible, non-crashing error state in the UI rather than a blank screen or unhandled exception.

## Out of Scope

- Load/performance testing (large exports, concurrent users) — single-user local dev/test tool.
- Real LLM/Places API calls in any automated test — all extraction and rule-suggestion tests use mocked clients, consistent with the core package's existing `tests/unit/` conventions (`test_extractor.py`, `test_resolver.py`, `test_providers.py`).
- Visual regression / cross-browser matrix testing beyond whatever TestSprite's default runner covers.
- Testing the ADR/documentation updates (Task 0 in backend.md/database.md) — those are reviewed by a human, not exercised by automated tests.
