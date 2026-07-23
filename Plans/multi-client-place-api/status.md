# Status — Multi-client Public Place API

**Started**: 2026-07-21
**Last updated**: 2026-07-21

---

## Lane Status

| Lane | Status | Reviewer | Notes |
|---|---|---|---|
| database | not started | reviewer-backend | No schema changes. Proceed immediately. |
| backend | not started | reviewer-backend | ADR 0006 must be accepted before URL-fetch code; TikTok spike must complete before TikTok routing. |
| frontend | not started | — | Out of scope. SPA header fix is a minor inline task for the backend implementer. |
| tests-e2e | not started | — | Requires service running with test env vars. TikTok E2E deferred until spike passes. |
| tests-other | not started | — | Unit + integration; most tests can run against mocked external calls. |
| review | not started | — | End-of-integration review. Run last, after all lanes report complete. |

---

## Implementation Gate Checklist

These two gates must be cleared before associated code merges. Check them off here when done.

- [ ] **Gate 1 — ADR 0006 accepted**: `docs/adr/0006-bare-url-ingestion.md` written and accepted. Unblocks: all URL-fetch code in backend lane.
- [ ] **Gate 2 — TikTok oEmbed spike completed**: outcome documented in ADR 0006. Unblocks: TikTok routing (`TIKTOK_ENABLED=True`) and TikTok-specific tests.

---

## Drift Log

_Append here when any lane discovers the spec is wrong. Do not edit lane files mid-flight — record the delta here and update the lane file only between handoffs._

- 2026-07-21: Lane files created from 2026-07-21-summary.md.

---

## Open Items

Carried over from brief's `OPEN_QUESTIONS` and planning decisions:

1. **Rate-limit counter persistence**: in-memory only (resets on restart). Accepted as known limitation. Document in ARCHITECTURE.md. If persistence is required later, an ADR 0003 amendment will be needed before adding a SQLite table (key-rate counters do not qualify as "review-tooling data" under the current addendum).

2. **oEmbed per-URL response cache**: resolved as in-scope. A short-TTL (300 s) in-memory cache in `service/app/url_cache.py` halves duplicate oEmbed calls for the same viral post URL. Cache stores the caption string only (not the full ExtractionResult) so different hint combinations still re-run the LLM step.

3. **Rate-limiter library**: resolved as minimal in-memory implementation (no slowapi dependency). `service/app/rate_limiter.py` with a `collections.deque` sliding window.

4. **ADR 0003 amendment scope**: if per-key metadata (`last_used_at`, `is_active`) is ever needed in SQLite for key rotation without restart, an amendment is required. Flag this to the user post-implementation. Current plan avoids this entirely by keeping keys in env.

5. **TikTok ToS language**: must be reviewed as part of ADR 0006 authoring (not deferred after the technical spike). Confirm whether the official `tiktok.com/oembed` endpoint is excluded from TikTok's prohibition on "automated scripts collecting information." Record the ToS URL and conclusion in ADR 0006.

6. **SPA local-dev auth**: the existing vanilla-JS SPA will receive 401 after auth is added. The backend implementer should inject the local dev key into the SPA's HTML as a `<meta>` or `<script>` tag (reading from env at startup, only for dev use). This is not a separate frontend handoff — handle inline during backend implementation.

7. **`run_url()` and deterministic rules**: current recommendation excludes rules post-processing from the URL path. Confirm with user before implementation if rules should apply to single-URL extractions.

8. **`PlaceResolver` interface**: verify that `city_hint` is already threaded to the resolver. If it is, adding `country_hint` and `state_hint` is a straightforward extension. If `city_hint` is a prompt-only param and not passed to the Google Places API call, that gap should also be closed in this feature.
