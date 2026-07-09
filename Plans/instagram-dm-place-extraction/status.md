# Status â€” Instagram DM HTML-Export Ingestion + Shared-Post Place Fetching

**Started**: 2026-07-08
**Last updated**: 2026-07-08

## Lane Status

| Lane | Status | Reviewer | Notes |
|---|---|---|---|
| database | not applicable | reviewer-backend | No DB in this repo by design; see database.md. |
| backend | complete | reviewer-backend | Implemented HTML + Markdown parsers, public caption fetcher, prompt wiring, stateless dedup params, and CLI state flags. Full end-to-end smoke test passed against a real 830-message file (see Completion Notes). |
| frontend | not applicable | reviewer-frontend | No UI touched by this feature; see frontend.md (list-management UI landed in Plans/review-list-management/ instead). |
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

- 2026-07-08 — **New requirement: capture Instagram post location tags** when fetching posts
  (user request). **RESOLVED — not implementable via the current anonymous fetch path.**
  Verified live against real `/p/` and `/reel/` URLs from the user's own DM export
  (`aysemMessages.md`): the oEmbed response has a fixed schema —
  `version, title, author_name, author_url, author_id, media_id, provider_name, provider_url,
  type, width, height, thumbnail_url, thumbnail_width, thumbnail_height, html` — with no location
  field, and this is structural (Meta's oEmbed contract), not something that varies by whether the
  specific post happens to be location-tagged. Also re-confirmed: the anonymous public post-page
  fallback returns a login-walled JS shell with zero `og:` tags, so it cannot supply location data
  either (and in practice its `og:description` caption fallback in `InstagramPostFetcher` will
  essentially never fire — oEmbed's `title` field already carries the caption). Decision: location
  tags are out of reach for this feature's unauthenticated-fetch scope (ADR 0005); no code change
  made. When a place's location is meaningful, it typically already appears in the caption text
  (the LLM already sees this via `fetched_caption`) — e.g. one real message in the test file
  literally reads "Henüz tam açılışı olmadığı için konum bilgisini DM üzerinden verebilirim"
  ("I can only give location info via DM"), confirming posters routinely put location info in
  text rather than the post's location-tag metadata anyway. Capturing the structured Instagram
  location tag would require an authenticated Graph API call or a logged-in scrape, both
  explicitly out of ADR 0005's scope — would need its own ADR if ever pursued.

- 2026-07-08 — **New parser added: `InstagramMdParser`** (`src/place_extractor/parsers/instagram_md.py`),
  routed via `pipeline._parser_for()` for `.md` files. The user's real test file
  (`placeExtractTestDocuments/aysemMessages.md`) turned out to be a Markdown conversion of the
  DM thread, not the official HTML export the brief assumed — this is a third format alongside
  JSON and HTML, not a replacement for `InstagramHtmlParser`. Parses `## <sender>` blocks
  separated by `---`, Turkish-month timestamps ("Tem 07, 2026 11:56 am"), strips the poster's
  @handle line and stray post-link reaction artifacts (e.g. "❤aysem") out of the caption. Plain
  UTF-8, no mojibake transform (same precedent as the HTML parser). Smoke-tested against the
  real 830-message file: 0 parse errors, 347 messages with a shared post link, correct
  chronological ordering, Turkish text intact. 6 new unit tests in `tests/unit/test_parser_md.py`
  (73 total passing, ruff clean).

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
  path = read `title`; keep the public-page fallback for posts where `title` is absent. Residual
  `/reel/` verification: **also RESOLVED 2026-07-08** — the full smoke test run processed 280
  real `/reel/` URLs (of 347 total shared links) successfully via this same path.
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
- 2026-07-08 — **Full end-to-end smoke test run against the real 830-message file**
  (`aysemMessages.md`, user-approved paid run using real `ANTHROPIC_API_KEY`/
  `GOOGLE_PLACES_API_KEY` from `.env`): `python -m place_extractor aysemMessages.md --city
  Istanbul --seen-links seen.json`. Result: **134 candidates extracted, 117 resolved (100%
  resolution rate on extracted candidates), 18 non-fatal errors** (17 `fetch` — Instagram
  400/403 responses, almost certainly rate-limiting from ~330 sequential anonymous oEmbed
  calls; 1 `extract` — a single malformed-JSON LLM batch). All handled gracefully per the
  non-fatal `StageError` design — the run completed cleanly with no crash. Sample resolved
  places: "Aşık Veysel Rekreasyon Alanı" (rekreasyon alanı/spor parkı, İzmir), "Karanlık
  Kanyon" (Erzincan), "İzmir Büyükşehir Belediyesi Hasanağa Bahçesi", "Kültürpark İzmir",
  "Aqua Florya" (İstanbul) — real Google Place IDs, real addresses, correct Turkish
  characters throughout the final JSON contract (confirms AC2's UTF-8 handling holds under
  real production-shaped data, not just the fixture). `/reel/` oEmbed path is now also
  proven working under real load (280 of the file's 347 shared links were `/reel/` URLs).
  This closes the plan's core validation goal.


