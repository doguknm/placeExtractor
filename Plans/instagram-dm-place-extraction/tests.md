# Tests — Instagram DM HTML-Export Ingestion + Shared-Post Place Fetching

**Lane**: tests
**Tools**: pytest (project convention; see `tests/unit/*.py`) — TestSprite (E2E) and Playwright MCP
do not apply to this feature (no UI, no new HTTP endpoints; see Out of Scope)
**Status**: not started
**Brief**: ./2026-07-08-summary.md

## Test Plan by Acceptance Criterion

| AC | Lane | Tier | Tool | Description |
|---|---|---|---|---|
| AC1 | backend | unit | pytest | New `tests/unit/test_parser_html.py`: parse a fixture HTML export (parallel to `tests/fixtures/export/`) with `InstagramHtmlParser`, assert output matches the same `NormalizedMessage` field values `InstagramJsonParser` produces for the equivalent JSON fixture (conversation, sender, sent_at, text, shared_url, share_title). |
| AC1 | backend | unit | pytest | Malformed HTML file → asserts `StageError(stage="parse")` returned, `parse()` does not raise (mirrors `test_broken_file_becomes_stage_error_not_crash` in `test_parser.py`). |
| AC2 | backend | unit | pytest | New Turkish-text HTML fixture (a `make_fixture_html.py`-style generator, parallel to `tests/fixtures/make_fixture.py`) built from real or accurately reconstructed export markup — assert parsed Turkish characters (`ç`, `ğ`, `ş`, `İ`) come through correctly *without* assuming the JSON export's `_fix_mojibake` transform applies; test must fail loudly if the wrong transform (or no transform) is applied. |
| AC3 | backend | unit | pytest | New `tests/unit/test_post_fetcher.py`: mock `httpx.Client` (pattern: `FakeHttp` in `test_resolver.py`) returning a canned oEmbed response with caption text; assert `InstagramPostFetcher.fetch()` returns that caption. |
| AC3 | backend | unit | pytest | Mock oEmbed response *without* caption text; assert fallback to public-page fetch is attempted and its extracted caption/description is returned. |
| AC3 | backend | integration | pytest | `tests/unit/test_pipeline.py` addition: `run()` with a fake `post_fetcher` returning known caption text — assert that text reaches the (fake) extractor's input, i.e. the message passed to `LLMExtractor.extract`/`build_user_prompt` includes the fetched caption, delimited like existing fields. |
| AC4 | backend | unit | pytest | Parametrized `test_post_fetcher.py` cases: 404 (deleted post), 429 (rate limit), network error (`httpx.ConnectError`), and empty/unexpected response (now-private account) — each asserts `fetch()` returns `(None, StageError(stage="fetch", item=shared_url, error=...))` and does not raise. |
| AC4 | backend | integration | pytest | `test_pipeline.py`: fake `post_fetcher` that raises/returns a fetch error for one message among several — assert `run()` completes, the error appears in `result.errors` with `stage="fetch"`, and other messages/candidates are still processed (mirrors `test_resolver_exception_becomes_stage_error_and_run_continues`). |
| AC5 | backend | unit | pytest | `test_pipeline.py`: call `run()` with `seen_links={<a message's shared_url>}` — assert that message is excluded from extraction entirely (fake extractor/fetcher never receives it; assert via call-count/spy, not just final output). |
| AC5 | backend | unit | pytest | `test_pipeline.py`: call `run()` with `known_places` containing a name/key that a resolved candidate would match — assert that place is absent from `result.places`, and present candidates unaffected. |
| AC5 | backend | unit | pytest | Assert `run()` never writes `seen_links`/`known_places` to disk — e.g. run inside a `tmp_path`-scoped test asserting no new files appear beyond the declared `--out` result file. |
| AC6 | backend | unit | pytest | `tests/unit/test_extractor.py` or a new prompt-focused test: assert `SYSTEM_PROMPT` (or the rendered prompt) includes example categories covering "bay", "beach", "natural spot", "viewpoint" (exact wording per what's implemented). |
| AC7 | backend | unit | pytest | Guard test: assert `RunStats` and `PlaceCandidate` field sets contain no new trending/popularity/ranking fields beyond what this brief's other ACs require (`model_fields` introspection), so scope creep is caught mechanically rather than only by review. |

## TestSprite PRD Summary

Not applicable. TestSprite (browser E2E) targets user-facing flows through a UI; this feature adds
no UI and no new HTTP endpoints — it is a pure Python-library change (new parser, new fetch stage,
new `run()` parameters) consumed via direct import or the existing CLI (`python -m place_extractor
<export> [--out ...] [--city ...]`). Verification is entirely pytest unit/integration testing per
the project's existing convention (`tests/unit/test_parser.py`, `test_pipeline.py`,
`test_resolver.py` establish the fixture/mocking patterns to follow — see the Test Plan table
above for how each AC maps onto that convention).

The repo's existing Playwright E2E suite (`tests/e2e/test_frontend_e2e.py`, `pytest-playwright`
dependency) belongs to a separate, unrelated prior feature (the `service/` review-tool SPA,
`Plans/review-frontend-rules/`) and is untouched by this brief.

## Out of Scope

- TestSprite E2E test generation — no UI/user flow exists for this feature to bootstrap tests
  against.
- Playwright MCP browser automation — no browser surface is added or changed.
- Any new/changed tests for the existing `service/` review-tool SPA or its database — unrelated to
  this brief.
- Live network tests against real Instagram endpoints (oEmbed/public-page) in the automated suite —
  all `PostFetcher` tests must mock `httpx.Client`, per the project's existing pattern for
  `GooglePlacesResolver` tests. A live validation spike (per backend.md's `TODO` on oEmbed response
  shape) is a one-off manual/implementation-time check, not part of the committed test suite.
