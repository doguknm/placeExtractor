You are implementing the **tests-e2e** lane of **Stateless /extract API** (plan slug: `extraction-api`).

## Task — step by step
1. Read `Plans/extraction-api/tests.md` — implement ONLY the **E2E / TestSprite** rows (AC7) and the "E2E tests (AC7) — TestSprite" + "TestSprite PRD Summary" sections.
2. Configure TestSprite against the live Railway deployment using env vars `RAILWAY_API_URL` and `PLACE_EXTRACTOR_API_KEY`.
3. Scenario 1 — health: `GET <RAILWAY_API_URL>/docs` → assert 200.
4. Scenario 2 — smoke extract: `POST <RAILWAY_API_URL>/extract` with header `X-Api-Key: <key>` and body `{"type":"raw_text","text":"Karaköy Lokantası in Karaköy Istanbul"}` → assert 200 and that response JSON has top-level keys `places`, `stats`, `errors`.
5. Scenario 3 — auth: same request WITHOUT `X-Api-Key` → assert 401 and body `{"detail":"Unauthorized"}`.
6. Assert HTTP status codes and response SHAPE only — never LLM content quality (places may be empty).

## Spec reference (frozen scope)
See `Plans/extraction-api/tests.md` §"E2E tests (AC7)" and §"TestSprite PRD Summary" — verbatim source of truth.

## Working rules
- This lane runs against the LIVE Railway URL and requires the backend deployed (AC7) first.
- **Test through the live HTTP API / TestSprite only — do NOT use or install Playwright; Playwright-based automation belongs to the tests-other lane.**
- If the spec is contradictory, STOP and describe the issue.
- Append a completion note to `Plans/extraction-api/status.md` (tests row) and a Drift Log entry if anything needed clarification.

---
_Open the project root as the workspace in Antigravity (Gemini 3 Pro) and paste the block above into the agent panel._
