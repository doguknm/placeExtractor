Implement the **tests-other** lane (unit + integration; pytest / TestClient) of **Stateless /extract API** (plan slug: `extraction-api`).

## Read first
- **Spec (test plan):** `Plans/extraction-api/tests.md` — implement the **unit** and **integration** tiers only (rows marked "unit" / "integration"). The **E2E / TestSprite** rows belong to the `tests-e2e` lane — do NOT implement those here.
- **Backend spec (what you are testing):** `Plans/extraction-api/backend.md` (Acceptance Criteria AC1–AC6, AC8–AC10)
- **Conventions:** `CLAUDE.md`, `AGENTS.md`

## Scope for this lane
- `pipeline.run_messages()` unit tests — import only `place_extractor.*`, no FastAPI. Happy path (`messages_parsed == 1`, `errors == []`), fetch-failure (StageError stage=="fetch"), and `run()`-delegation test.
- API integration tests via `TestClient(create_api_app(api_settings=ApiSettings(place_extractor_api_keys="test-key-abc", api_max_upload_mb=1)))`. Stub `LLMExtractor.extract` → `([], [])` and `GooglePlacesResolver.resolve` to avoid live API calls. Cover AC1–AC6, AC10 per the spec table.
- AC8 (ADR file exists + headings), AC9 (API key value never in response body) as unit checks.
- Review-service non-regression (AC10): run existing `service.app.main:create_app` tests unchanged.

## Working rules
- Do NOT hit the Railway URL or any live network. All external calls stubbed.
- Playwright is permitted in THIS lane if needed, but these are HTTP-level tests — `TestClient` is sufficient; prefer it.
- Run the suite; all tests pass before reporting complete. Update `Plans/extraction-api/status.md` (tests row).

---
_Paste into a Claude Code session at the project root. Can run in parallel with the frontend lane (there is none here)._
