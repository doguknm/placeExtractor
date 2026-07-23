# Handoff — review lane (Claude)

Paste the block below into a Claude Code session opened at the project root, once all lanes report complete.

`````
Perform the **end-of-integration review** of **Multi-client Public Place API**. All lanes are
reported complete — verify the integration as a whole before the feature is called done.

## Review scope (full package)

1. **Acceptance criteria** — verify every AC from every lane (listed below). For E2E-covered ACs,
   confirm the `status.md` note rather than re-driving the service.
2. **Full test suite** — run it; all tests must pass. Investigate and fix failures rather than
   waiving them.
3. **Code review** — run `/code-review` on the integration diff (changes since the plan started).
   Fix trivial findings directly; report the rest ranked by severity.
4. **Drift log** — read `Plans/multi-client-place-api/status.md` Drift Log; confirm every entry was
   resolved or is consciously accepted. Flag unresolved drifts.
5. **Documentation sync obligations** (global CLAUDE.md Maintenance Obligations): README,
   ARCHITECTURE/AGENTS, CHANGELOG `[Unreleased]`, and a Recurring Problems entry for anything this
   feature surfaced. Then run `/sync-docs` and `/sync-memory`.

## Security review — this feature makes the service publicly reachable for the first time

The service was previously documented as a "single-user local dev/test tool" with no auth. Give
these specific attention:

- **Gate compliance**: `docs/adr/0006-bare-url-ingestion.md` exists, is accepted, and covers scope,
  both platforms, the TikTok ToS review note, SSRF mitigations, spike outcome, and rate-limit risk.
  Confirm no URL-fetch code merged before the ADR. Confirm `TIKTOK_ENABLED` matches the spike result.
- **Key leakage**: grep the diff for any path where a raw `X-API-Key` value could reach a log record,
  an error body, or a response header. Only the resolved client name should propagate.
- **SSRF**: confirm domain-allowlist validation runs before any network I/O, that the scheme check
  rejects non-http(s), and that redirect following is capped.
- **Layering**: confirm nothing under `src/place_extractor/` imports FastAPI. `ContentFocus` and
  `FetchFailedError` must be core-side and framework-free.
- **No DB drift**: confirm no SQLite table was added for keys, rate-limit counters, or the oEmbed
  cache — that would breach the ADR 0003 addendum's "review-tooling data only" scope.
- **Error contract**: confirm `POST /extract/url` never returns 200-with-empty-places on a fetch
  failure (AC10), and that it touches no `review_drafts` rows.

## Brief

`Plans/multi-client-place-api/2026-07-21-summary.md` — read verbatim.
Supporting context: `Plans/multi-client-place-api/research.md`.

## Acceptance criteria by lane

**`Plans/multi-client-place-api/backend.md` — Acceptance Criteria**
- AC1: POST /ingest accepts `content_focus`, `country_hint`, `state_hint`; with none set, output is
  byte-for-byte identical to before.
- AC2: POST /extract/url returns `{places:[...], errors:[...]}` synchronously — no job_id, no
  polling, no ReviewDraft records.
- AC3: Every endpoint returns 401 for a missing or unrecognised `X-API-Key`; key values never appear
  in logs or error responses.
- AC4: Per-client per-minute rate limiting, env-configured, default 60 RPM each; exceeding → 429.
- AC5: CORS headers present for origins in `PLACE_EXTRACTOR_CORS_ORIGINS`; absent/empty → no headers.
- AC6: 422 `unsupported_platform` for any domain outside the allowlist, before any network request.
- AC7: `ContentFocus` StrEnum in core models with `venue`/`natural_area`; prompt gains a focus block;
  no places dropped.
- AC8: A new `ContentFocus` value needs only an enum append plus one `_FOCUS_LABELS` entry.
- AC9: `country_hint`/`state_hint` reach both the prompt geographic block and the `PlaceResolver`,
  via `run()` and `run_url()`.
- AC10: 502 `{"error":"fetch_failed","detail":"..."}` when oEmbed yields no caption; never a 200.
- AC11: TikTok spike documented in ADR 0006; pass → enabled, fail → 422 `tiktok_not_yet_supported`.
- AC12: ADR 0006 exists, covers all required sections, accepted before any URL-fetch code merged.
- AC13: CHANGELOG.md, README.md, ARCHITECTURE.md updated.

**`Plans/multi-client-place-api/database.md` — Acceptance Criteria**
- AC-DB1: Service starts and operates with no migration run as part of this feature.
- AC-DB2: Existing migration history unmodified.

**`Plans/multi-client-place-api/frontend.md` — Acceptance Criteria**
- None owned by this lane (out of scope). Confirm only that the existing SPA in `service/static/`
  still works against the now-authenticated endpoints — the backend implementer owned that inline fix.

**`Plans/multi-client-place-api/tests-e2e.md`** — confirm all five flows ran green: authenticated
upload, synchronous URL extraction, auth rejection, domain rejection, rate limiting, plus the 502
contract test. TikTok E2E deferred.

**`Plans/multi-client-place-api/tests-other.md`** — confirm the per-AC unit/integration table is
fully implemented, including the two inherited-gotcha regression guards (thinking blocks; the URL
path issuing no `review_drafts` query).

## Current status

Read `Plans/multi-client-place-api/status.md` verbatim — including the Implementation Gate Checklist
(both gates must be ticked) and Open Items 1–8. Open Items 7 (`run_url()` and deterministic rules)
and 8 (`PlaceResolver` `city_hint` threading) were flagged for resolution during implementation;
confirm each was actually resolved and recorded, not silently dropped.

## Output

- Findings ranked by severity (blocker / should-fix / nit), each with `file:line`.
- What was fixed inline vs. what needs a decision from the user.
- Update the review row in `Plans/multi-client-place-api/status.md` when complete.
`````

---

Paste the block above into this Claude Code session (or a new one) as your next message.
No external relay needed. Run this last, after all other lanes report complete.
