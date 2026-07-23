# Handoff — tests-e2e lane (Antigravity / Gemini 3 Pro)

Paste the block below into the Antigravity agent panel, with the project root open as the workspace.

`````
You are implementing the **tests-e2e** lane of **Multi-client Public Place API** in this project.

## Task — step by step

1. Read `Plans/multi-client-place-api/tests-e2e.md` in full — it is the frozen spec for this lane.
2. Set up the test environment: start the service with `PLACE_EXTRACTOR_API_KEY_WEB=test-key-web`,
   `PLACE_EXTRACTOR_API_KEY_IOS=test-key-ios`, and real `ANTHROPIC_API_KEY` / `GOOGLE_PLACES_API_KEY`.
3. Write E2E flow 1 — authenticated file upload: POST /ingest with a valid Instagram export,
   `X-API-Key`, `content_focus=venue`, `country_hint=Turkey`, `state_hint=Istanbul`; expect
   `{job_id, status:"pending"}`; poll GET /jobs/{id} with the same key until `succeeded`; assert the
   result contains `places`.
4. Write E2E flow 2 — single-URL extraction: POST /extract/url with a real public Instagram reel URL,
   `content_focus:["venue"]`, `city_hint:"Istanbul"`; assert a synchronous
   `{places:[...], errors:[...]}` body arriving in under 30 s.
5. Assert flow 2 creates no job: the URL just extracted does not appear in the jobs listing.
6. Write E2E flow 3 — auth rejection: POST /ingest with no `X-API-Key` → 401. Repeat for
   GET /jobs/{id} and POST /extract/url. Then POST /ingest with `X-API-Key: invalid-value` → 401.
7. Write E2E flow 4 — domain rejection: POST /extract/url with
   `url:"https://youtube.com/watch?v=abc"` → 422, `detail:"unsupported_platform"`. Repeat with
   `url:"ftp://instagram.com/p/xyz"` → same result.
8. Write E2E flow 5 — rate limiting: restart the service with
   `PLACE_EXTRACTOR_RATE_LIMIT_WEB_RPM=5`, submit 6 requests to POST /extract/url, assert the 6th
   returns 429.
9. Write the 502 contract test: POST /extract/url with a URL that reliably yields no oEmbed caption
   (a known-deleted post, or stub the oEmbed call at the network level) → 502 with
   `error:"fetch_failed"`. Assert it is **not** a 200 with an empty places list.
10. Run every flow against the live service and record pass/fail per flow.

## Spec reference (frozen scope)

`Plans/multi-client-place-api/tests-e2e.md` — read it verbatim; it contains the full TestSprite PRD
summary, the per-AC test table (AC2, AC3, AC4, AC6, AC10), and the test environment requirements.
Do not add tests outside that table.

## Project conventions

From the project `CLAUDE.md` hard constraints, the two that bind this lane:
- Secrets only via env; **never logged**. When a request is rejected with 401, confirm the key value
  appears nowhere in the response body or headers.
- No scraping, no Graph API, no yt-dlp. Your test URLs must be public posts fetched through the
  service's own oEmbed path — do not build any independent fetching to construct fixtures.

Recurring problem worth knowing: extraction can silently return 0 places when a model's thinking
blocks are mishandled. If flow 1 or 2 comes back `succeeded` with an empty `places` list, that is a
real finding — report it rather than relaxing the assertion.

## Architecture reference

The service is an async, job-based FastAPI wrapper: POST /ingest starts a job, GET /jobs/{id} is
polled. `POST /extract/url` is the deliberate exception — fully synchronous, no job, no review
workflow, no `ReviewDraft` rows. Per-item pipeline failures are normally non-fatal `StageError`
entries, but the single-URL path has no fallback text, so a fetch failure is a hard 502 by design.

## Cross-lane context (read-only)

From `Plans/multi-client-place-api/frontend.md` — **Acceptance Criteria**:

> None owned by this lane.

The frontend lane is out of scope for this feature: the website and iPhone app are external clients
the user builds separately. There is therefore **no UI to drive** — this lane's E2E tests exercise
the HTTP API directly against the running service.

## Design latitude

You may make independent decisions on:
- Test file organisation and naming, as long as each spec'd flow is a distinct, identifiable test
- How you stub the oEmbed failure for step 9 (network-level stub vs. known-deleted URL)
- Retry/wait strategy when polling job status in flow 1

You may NOT change anything outside the scope of this plan, alter existing unrelated behaviour, or
deviate from the spec's named elements — endpoint paths, header name `X-API-Key`, error detail
strings (`unsupported_platform`, `fetch_failed`), or status codes.

## Working rules

- **Test through the live service over HTTP only — do NOT use or install Playwright;
  Playwright-based automation belongs to the tests-other lane.**
- TikTok E2E tests are deferred until the TikTok spike passes and `TIKTOK_ENABLED=True`. Do not
  write them now.
- If you discover the spec is wrong or contradictory, STOP. Describe the issue precisely and wait.
- When done, verify every acceptance criterion against the running service before reporting complete.
- Append a one-line completion note to `Plans/multi-client-place-api/status.md` under the tests-e2e
  row, plus a Drift Log entry if any spec item needed clarification mid-flight.
`````

---

Open the project root as the workspace in Antigravity, then paste the block above into the agent
panel (Gemini 3 Pro).
Review the agent's plan before letting it execute, and verify the result yourself before closing the
lane — Antigravity applies its own design judgment where latitude is granted.

Run this lane **after** the backend lane is merged.
