# Status â€” Instagram DM HTML-Export Ingestion + Shared-Post Place Fetching

**Started**: 2026-07-08
**Last updated**: 2026-07-08

## Lane Status

| Lane | Status | Reviewer | Notes |
|---|---|---|---|
| database | not applicable | reviewer-backend | No DB in this repo by design; see database.md. |
| backend | complete | reviewer-backend | Implemented HTML parser, public caption fetcher, prompt wiring, stateless dedup params, and CLI state flags. |
| frontend | not applicable | reviewer-frontend | No UI touched by this feature; see frontend.md. |
| tests | complete | â€” | Added parser/fetcher/pipeline/prompt/scope guard unit tests; full suite passing. |

## Drift Log

_Append here when any lane discovers the spec is wrong. Do not edit lane files mid-flight._

- 2026-07-08 â€” User decision: input is **hand-picked single HTML files, one at a time** (not a
  full export directory tree). `InstagramHtmlParser` accepts a single loose HTML file; no
  directory globbing.
- 2026-07-08 â€” User decision: **CLI owns dedup-state convenience (Option A)**. `__main__.py`
  gains `--seen-links <path>` and `--known-places <path>` flags; the CLI reads the JSON file
  before the run and writes newly-examined links back after. The core library stays stateless â€”
  its API takes `seen_links`/`known_places` as plain parameters; only the CLI wrapper touches
  the state file.
- 2026-07-08 — **Spec change after backend completion: `known_places` secondary dedup removed**
  (supersedes AC5's second half and the "Matching key" resolution below). Rationale: host
  systems would have to ship their entire known-place list with every request, bloating request
  size for unnecessary processing. Dedup is now: (1) `seen_links` link-level skip before
  fetch/extract — unchanged; (2) intra-run place-level dedup keyed on Google `place_id` (falling
  back to `shared_url`, then normalized name), so two different links resolving to the same
  place yield one row in `result.places` — this already existed and is covered by
  `test_dedupes_on_place_id`. Removed: `run(known_places=...)` param, `--known-places` CLI flag,
  `_is_known_place`/`_normalize_place_key` helpers, and the known_places skip test. Callers that
  already store a place simply upsert on their side using the documented idempotency key.

## Open Items

- ~~ADR 0005 must be authored and accepted before `PostFetcher` is implemented~~ â€” **RESOLVED
  2026-07-08**: `docs/adr/0005-public-post-caption-fetch.md` authored and accepted (user
  decision). Scope: unauthenticated fetch of public post captions reachable from an exported
  `shared_url` only; no sessions, no crawling, Graph API/yt-dlp still forbidden. Backend lane
  unblocked.
- ~~Exact oEmbed response shape unverified~~ â€” **RESOLVED 2026-07-08** by live spike against a
  real public post (`/p/BsOGulcndj-/`): `https://www.instagram.com/api/v1/oembed/?url=<post-url>`
  returns HTTP 200 tokenless, and the full caption is a **discrete JSON field: `title`** (plus
  `author_name`, `media_id`). No need to parse the embed `html` fragment. `PostFetcher` primary
  path = read `title`; keep the public-page fallback for posts where `title` is absent. Residual:
  not yet verified against a `/reel/` URL â€” check during implementation with a real reel link
  from the export.
- ~~Whether the HTML export shares the JSON export's latin-1/UTF-8 mojibake behavior, a different
  encoding bug, or none at all~~ - **RESOLVED 2026-07-08** with a dedicated reconstructed
  official-HTML fixture containing Turkish UTF-8 text; parser reads HTML as UTF-8 and does not apply
  the JSON mojibake transform.
- ~~Whether fetched caption text should overwrite/extend `NormalizedMessage.share_title`, or whether
  the model needs a new field (e.g. `fetched_caption`)~~ - **RESOLVED 2026-07-08**: added
  `NormalizedMessage.fetched_caption` so parsed export data remains unchanged and live enrichment is
  explicitly fenced in the prompt.
- ~~Matching key for `known_places` secondary dedup (candidate name vs. resolved name vs. place_id,
  and any normalization)~~ - **RESOLVED 2026-07-08**: compare case/whitespace-normalized
  `place_id`, `resolved_name`, and candidate name against caller-supplied `known_places`.

## Completion Notes

- 2026-07-08 - Backend lane implemented and verified with `python -m pytest` (68 passed, 1 existing FastAPI/Starlette deprecation warning) and `ruff check src tests`. `/reel/` oEmbed live validation remains pending because no real reel URL from the export was available in-repo.


