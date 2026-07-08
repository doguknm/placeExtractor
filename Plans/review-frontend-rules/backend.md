# Backend — Review Frontend + Rule-Learning System

**Lane**: backend
**Tool**: Codex CLI
**Status**: not started
**Brief**: ./2026-07-06-summary.md
**Depends on**: ./database.md (schema, and the ADR 0003 amendment it carries, must be implemented and reviewed first)

## Goal

Build the not-yet-existing `service/` FastAPI wrapper (Step 7 of `Plans/instagram-export-ingestion.md`) with endpoints for upload/job/status, per-field review-session editing, batch approval, and rules CRUD/approve/reject/manual-add/suggest — plus a small, plain-data rule-application extension point added to the core `src/place_extractor/` package so the service can feed approved rules back into future extractions without the core ever importing SQLite or FastAPI.

## Task 0 — Documentation updates (do first, before endpoints)

This task is explicitly called out in the brief's OPEN_QUESTIONS and must land before or alongside the schema work in `database.md`:

1. Amend `docs/adr/0003-host-owned-storage.md`: add a "Consequences" note (or a superseding `docs/adr/0005-review-tooling-storage.md` — prefer amending 0003 in place with a dated addendum, since the core principle is unchanged, only its scope is clarified) stating that `service/`'s SQLite store is scoped to **review-tooling data** (jobs, review sessions, edit history, rules, pending-review drafts) and is explicitly **not** the "domain data" (final `ResolvedPlace` records) the ADR forbids persisting long-term. The host-owned-storage principle for final output is unchanged.
2. Update `Plans/instagram-export-ingestion.md` Step 7 description: replace "No DB — in-memory/filesystem job store is enough for v1" with a note that Step 7 now includes a SQLite-backed review/rules store per the ADR 0003 amendment, and link to this feature's `Plans/review-frontend-rules/` lane files as the authoritative spec for that store.

## Core package addition (still DB-free, still FastAPI-free)

New module `src/place_extractor/tagging.py`:

```python
class TaggingRule(BaseModel):
    """Plain-data rule shape. service/ converts its SQLite `rules` rows into these
    before calling pipeline.run(); this module never touches SQLite or FastAPI."""
    rule_type: Literal["keyword", "regex"]
    pattern: str
    field: str        # target field: "category_hint" | "keywords" | "resolution_confidence"
    action: Literal["set_category", "add_keyword", "boost_confidence"]
    value: str | None = None  # value to set/add; unused for boost_confidence

def apply_rules(candidates: list[PlaceCandidate], rules: list[TaggingRule]) -> list[PlaceCandidate]:
    """Deterministic post-LLM tagging step. Runs after LLMExtractor.extract(),
    before resolution. Pure function, no I/O."""

def build_rule_hints(rules: list[TaggingRule]) -> str:
    """Renders approved rules as a few-shot hint block to append to the extraction
    SYSTEM_PROMPT (extraction/prompts.py). Returns "" if rules is empty."""
```

`pipeline.run(...)` gains an optional `rules: list[TaggingRule] | None = None` parameter:
- If provided, `build_rule_hints(rules)` is appended to the system prompt passed to `LLMExtractor` (few-shot hint injection, AC8b).
- After `extractor.extract(messages)` returns candidates, `apply_rules(candidates, rules)` runs before the resolution loop (deterministic tagging, AC8a).
- `rules=None` (default) preserves current behavior exactly — no behavior change for existing CLI/tests.

This is core-package work (Codex CLI, same lane as the service) but ships with unit tests under `tests/unit/test_tagging.py` following the existing mocked-LLM/mocked-HTTP conventions in `tests/unit/`.

## Endpoints

All endpoints live under `service/app/main.py` (+ `service/app/routers/` if the file grows large). No auth — single-user local dev/test tool (brief OUT_OF_SCOPE).

| Method | Path | Auth | Request shape | Response shape | Status codes |
|---|---|---|---|---|---|
| POST | `/ingest` | none | `multipart/form-data`: `file`, `city_hint?` | `{"job_id","status":"pending"}` | 201; 400 invalid file type; 413 file exceeds size cap |
| GET | `/jobs/{job_id}` | none | — | `{"job_id","status","session_id","error_message","stats"}` | 200; 404 unknown job |
| GET | `/jobs/{job_id}/review` | none | — | `{"session_id","drafts":[...]}` | 200; 404 unknown job/session; 409 job not yet `succeeded` |
| PATCH | `/jobs/{job_id}/review/{draft_id}` | none | `{"field","value"}` | `{"draft_id","updated_field","new_value"}` | 200; 400 unknown/non-editable field; 404 unknown draft; 409 session already approved |
| POST | `/jobs/{job_id}/approve` | none | — | `ExtractionResult` JSON (`{"contract_version","places","stats","errors"}`) | 200; 404 unknown job/session; 409 already approved |
| GET | `/rules` | none | query `status?` | `{"rules":[...]}` | 200 |
| POST | `/rules` | none | `{"rule_type","pattern","field","action","value?"}` | rule object, `status` forced to `"approved"` | 201; 400 invalid pattern (e.g. regex fails `re.compile`) or invalid `field`/`action` combination |
| PATCH | `/rules/{rule_id}` | none | `{"status":"approved"\|"rejected"}` | rule object | 200; 404 unknown rule; 409 rule not currently `pending` |
| POST | `/rules/suggest` | none | `{"session_id"}` | `{"proposed":[...]}` (may be empty) | 200; 404 unknown session; 502 LLM call failed after retries |

## Business Logic

1. **Upload validation**: accept only `.zip` (Instagram "Download your information" export shape per ADR 0001); reject other extensions with 400. Enforce a size cap via a new `service`-scoped setting (`service_max_upload_mb`, default 50) — reject over-cap uploads with 413 before writing to disk.
2. **Job execution**: `POST /ingest` creates a `jobs` row (`status="pending"`), returns immediately, and runs extraction in a FastAPI `BackgroundTasks` callback (or `asyncio.create_task`) that: sets `status="running"`, saves the upload to a temp path, fetches all `rules` with `status="approved"`, maps them to `TaggingRule` objects, calls `place_extractor.pipeline.run(export_path, city_hint=..., rules=approved_rules)`, and on success creates one `review_sessions` row plus one `review_drafts` row per `ResolvedPlace` (see database.md), then sets `status="succeeded"`. Any exception (parse, extraction, resolver, or persistence) is caught and sets `status="failed"` with `error_message=str(exc)` — the service process must never crash on a bad export or LLM error, matching the core's own per-item error philosophy (`ARCHITECTURE.md` "Error philosophy").
3. **Review-draft field editing**: `PATCH /jobs/{id}/review/{draft_id}` accepts a `field` from an explicit allowlist mapped to the nested `ResolvedPlace`/`PlaceCandidate` shape: `candidate.name`, `candidate.category_hint`, `candidate.city_hint`, `candidate.keywords` (list), `candidate.user_comment`, `resolved_name`, `address`, `lat`, `lng`, `place_id`, `resolution_confidence`. Any other field name is rejected with 400. On success: read `current_json`, apply the field change, re-validate against the `ResolvedPlace` Pydantic model (reject 400 on type mismatch, e.g. non-numeric `lat`), write back `current_json`, and append one `edit_history` row (`field_name`, `old_value`, `new_value`).
4. **Approve**: `POST /jobs/{id}/approve` reads all `review_drafts.current_json` for the session, deserializes each into `ResolvedPlace`, assembles an `ExtractionResult` (recomputing `stats` from the current draft set), marks `review_sessions.status="approved"` with `approved_at=now()`, and returns the `ExtractionResult` as the response body — this response **is** the versioned JSON contract handoff (AC4). The service does not write this assembled result into any new domain-data table; the review-tooling rows themselves remain subject to the retention policy in `database.md` (short grace period, then purged), never treated as a system of record.
5. **Rule validation**: `POST /rules` validates `rule_type` ∈ {`keyword`,`regex`}; for `regex`, `re.compile(pattern)` must succeed (400 with the compile error otherwise); `field` ∈ {`category_hint`,`keywords`,`resolution_confidence`} and `action` must be consistent with `field` (e.g. `boost_confidence` only valid with `field="resolution_confidence"`). Manually-added rules are created with `status="approved"` and `source="manual"` directly — no pending gate — because the user directly authored and vetted the rule by typing it in; this mirrors PEGADocRag's custom-rule-upload behavior. LLM-*proposed* rules (`source="llm_suggested"`) always start `status="pending"` and require explicit approval (AC5/AC7).
6. **Rule approve/reject**: `PATCH /rules/{id}` only accepts the transition from `status="pending"` to `"approved"`/`"rejected"`; any other current status returns 409 (rules are not re-opened once decided — a rejected or already-approved rule must be re-added manually if the user changes their mind, keeping the state machine simple per CLAUDE.md's "no speculative flexibility").
7. **Rule suggestion (on-demand only, no background trigger)**: `POST /rules/suggest` loads every `review_drafts` row for `session_id` where `original_json != current_json`, builds one LLM prompt per session (not per draft, to bound cost) that fences **all** edited free-text fields (`candidate.name`, `candidate.user_comment`, `candidate.category_hint`, and any edited `resolved_name`/`address`) inside an untrusted-content delimiter block (same `<messages>`-style fencing convention as `extraction/prompts.py`, since this is still user-controlled/edited text), asks the model to propose 0–N generalizable `TaggingRule`-shaped rules with a `rationale` string, and inserts each proposal as a `rules` row with `status="pending"`, `source="llm_suggested"`. Reuses `place_extractor.extraction.providers.create_llm_client` for the actual call (same retry/error mapping as extraction) — do not build a second LLM client.
8. **Rule application in future jobs**: only `rules.status="approved"` rows are ever loaded for a new `POST /ingest` run (step 2) — pending and rejected rules never affect extraction.
9. **Retention housekeeping**: implement the purge as a small maintenance function (`service/app/cleanup.py`) invoked at service startup and optionally exposed as an internal `POST /internal/cleanup` for manual/cron invocation — see `database.md` Migration Strategy / Data Backfill for the exact TTL policy. This is not on the request-hot-path of any user-facing endpoint.

## Schema Dependencies

- `jobs.id`, `jobs.status`, `jobs.export_filename`, `jobs.city_hint`, `jobs.error_message`, `jobs.created_at`, `jobs.updated_at`
- `review_sessions.id`, `review_sessions.job_id`, `review_sessions.status`, `review_sessions.approved_at`
- `review_drafts.id`, `review_drafts.session_id`, `review_drafts.candidate_index`, `review_drafts.original_json`, `review_drafts.current_json`
- `edit_history.draft_id`, `edit_history.field_name`, `edit_history.old_value`, `edit_history.new_value`, `edit_history.edited_at`
- `rules.id`, `rules.status`, `rules.rule_type`, `rules.pattern`, `rules.field`, `rules.action`, `rules.value`, `rules.source`, `rules.rationale`, `rules.created_at`, `rules.decided_at`

## Auth and Permissions

None. This is a single-user local dev/test tool (brief OUT_OF_SCOPE: "Multi-user auth/permissions"). The service should bind to localhost by default; no API keys or session tokens are required to call any endpoint. `TODO:` if this tool is ever exposed beyond localhost, auth must be added before that happens — out of scope for this feature.

## Acceptance Criteria

- AC1: `POST /ingest` rejects non-`.zip` uploads (400) and over-cap uploads (413); valid uploads create a `jobs` row and return `status="pending"` immediately.
- AC2: `GET /jobs/{id}` reflects `pending → running → succeeded|failed` as the background task progresses; a failed extraction never crashes the process and always yields `status="failed"` with a populated `error_message`.
- AC3: `GET /jobs/{id}/review` returns one draft per resolved place with the full editable field set; `PATCH .../review/{draft_id}` persists edits to `current_json` and appends an `edit_history` row, rejecting unknown fields with 400.
- AC4: `POST /jobs/{id}/approve` returns a valid `ExtractionResult` JSON built from the current (edited) draft state, and does not create any new long-term domain-data store.
- AC5: `GET /rules` and `PATCH /rules/{id}` support listing by status and approving/rejecting pending rules; non-pending transitions return 409.
- AC6: `POST /rules` validates pattern/field/action consistency and creates manually-added rules as immediately `approved`.
- AC7: `POST /rules/suggest` diffs `original_json` vs `current_json` for a session, delimits all edited free text as untrusted input in the LLM prompt, and inserts proposals as `pending`/`llm_suggested` rules.
- AC8: `pipeline.run(..., rules=[...])` applies deterministic tagging via `apply_rules` and injects few-shot hints via `build_rule_hints` into the extraction system prompt; `rules=None` leaves existing behavior unchanged.

## Out of Scope

- Any new export-format ingestion (WhatsApp/Telegram/HTML parsers).
- Background/automatic rule suggestion triggers — on-demand button/endpoint only.
- Deleting rules (only status transitions and creation are supported).
- Multi-user auth, rate limiting, or remote/non-localhost deployment hardening.
- Persisting the approved `ExtractionResult` as a queryable domain-data table inside placeExtractor — the approve response is the handoff; host projects own storage from there (ADR 0003).
