# Backend — Instagram DM HTML-Export Ingestion + Shared-Post Place Fetching

**Lane**: backend
**Tool**: Codex CLI
**Status**: not started
**Brief**: ./2026-07-08-summary.md
**Depends on**: ./database.md (not applicable — no schema work in this feature; see database.md)

## Goal

Add `InstagramHtmlParser` (parallel to the existing JSON parser) and a new stateless `PostFetcher`
stage that resolves a shared Instagram post URL into caption text via unauthenticated fetch, wire
that caption into the existing LLM-extraction prompt, and add caller-supplied `seen_links` /
`known_places` dedup parameters to `pipeline.run()`. This is a pure Python-library change: no
FastAPI, no DB, no UI. All work lands in `src/place_extractor/`.

**Prerequisite — ADR 0005 (do this first, before writing `PostFetcher`):**
`CLAUDE.md`/`AGENTS.md`/ADR 0001 currently state "No scraping, no Graph API... file-based export
only." Fetching a shared post's caption from a live Instagram URL is new network enrichment that
ADR 0001 did not authorize (ADR 0001 addressed pulling *DM history itself*, not resolving a link
already present in an export). Do not treat this brief as silent authorization to override a
written hard constraint. Before or alongside implementing `PostFetcher`:
1. Author `docs/adr/0005-public-post-caption-fetch-exception.md` following the existing ADR format
   (Status/Context/Decision/Consequences, see `docs/adr/0001-file-based-ingestion.md` for style).
2. Scope the exception narrowly:
   - Applies only to resolving caption/description text for a **public** post/reel URL that was
     already present in a parsed DM export (`shared_url`) — never to bulk scraping, never to
     pulling DM history, never to private/authenticated access.
   - Unauthenticated only: tokenless oEmbed and/or public post-page HTML fetch. No login session,
     no cookies, no Graph API app-review-gated calls.
   - Explicitly does not authorize Playwright-session/login-based fetching (that remains out of
     scope per the brief; deferred if the account ever goes private).
   - Note the risk: if Instagram closes the tokenless oEmbed path or the account goes private, this
     stage must degrade to non-fatal `StageError`s (AC4), not silently fall back to scraping.
3. Update `CLAUDE.md`/`AGENTS.md` hard-constraints bullet ("No scraping, no Graph API, no
   yt-dlp...") to reference ADR 0005 alongside ADR 0001, so the docs don't contradict shipped
   behavior.
4. Get this ADR reviewed/accepted before merging `PostFetcher`; do not implement the fetch stage
   speculatively while the ADR is still a draft.

## Public Interfaces (library, no HTTP endpoints)

This package must not import FastAPI (ADR 0002) and this brief adds no `service/` routes. The
"contract" other code depends on is the parser protocol, the new fetcher protocol, and `run()`'s
signature.

| Module | Symbol | Signature | Behavior |
|---|---|---|---|
| `parsers/instagram_html.py` (new) | `InstagramHtmlParser` | `.parse(export_path: Path) -> tuple[list[NormalizedMessage], list[StageError]]` | Implements `MessageParser` protocol (`parsers/base.py`); parses Instagram's official HTML export into the same `NormalizedMessage` shape as `InstagramJsonParser`. Malformed files → `StageError(stage="parse")`, never raises. |
| `fetching/base.py` (new, mirrors `resolution/base.py`) | `PostFetcher` (Protocol) | `.fetch(shared_url: str) -> tuple[str | None, StageError | None]` | Extension point: today's implementation is oEmbed+page-fallback; future adapters (e.g. other platforms) can implement the same protocol. |
| `fetching/instagram_post.py` (new) | `InstagramPostFetcher` | `InstagramPostFetcher(settings: Settings, client: httpx.Client \| None = None)` + `.fetch(shared_url)` | Calls tokenless oEmbed first; falls back to public post-page fetch if oEmbed lacks caption text. Injectable `httpx.Client` for test mocking, mirroring `GooglePlacesResolver`'s constructor pattern. |
| `pipeline.py` (modified) | `run(...)` | adds `seen_links: set[str] \| None = None`, `known_places: set[str] \| None = None`, `post_fetcher: PostFetcher \| None = None` params | Filters before fetch/extract (seen_links) and after resolution (known_places); defaults `post_fetcher` to a real `InstagramPostFetcher`, same pattern as `resolver` defaulting to `GooglePlacesResolver`. |
| `extraction/prompts.py` (modified) | `build_user_prompt` | unchanged signature | Extended to also render fetched caption text, delimited identically to `text`/`share_title` today. |

## Business Logic

1. **Author ADR 0005** per the prerequisite above — blocking step before `PostFetcher` lands.
2. **`InstagramHtmlParser`**:
   - Mirror `InstagramJsonParser`'s structure: accept a directory or `.zip`, glob for the HTML
     export's message files (assume a directory tree parallel to
     `messages/inbox/<thread>/message_*.html` unless the real export layout differs — verify
     against an actual sample before locking the glob pattern; see Open Items).
     `TODO: confirm whether the user supplies a full export directory tree or hand-picked single
     files per thread — affects whether the parser globs recursively or accepts one loose file
     (brief OPEN_QUESTIONS, unresolved).`
   - Extract the same fields as the JSON parser: `conversation`, `sender`, `sent_at`, `text`,
     `shared_url`, `share_title`.
   - Sort messages ascending by `sent_at` (matches `InstagramJsonParser._parse_dir`).
   - Apply the same `_MIN_TEXT_LEN` (or equivalent) filtering convention used by the JSON parser
     for consistency, unless the HTML export's structure makes that inappropriate — document the
     choice in code comments if it diverges.
   - Per-file parse failures → `StageError(stage="parse", item=<file path>, error=...)`, never
     raise (same contract as `InstagramJsonParser._parse_dir`).
   - **Do not reuse `_fix_mojibake` by assumption.** AC2 requires independently verifying the HTML
     export's encoding behavior with a real/accurately-reconstructed Turkish-text fixture before
     deciding whether the same latin-1→UTF-8 re-decode applies, a different transform is needed,
     or no transform is needed at all.
   - HTML parsing library: the project currently has no HTML-parsing dependency in
     `pyproject.toml` (`dependencies` = pydantic, pydantic-settings, httpx, anthropic). Decide and
     add one (e.g. `beautifulsoup4` or stdlib `html.parser`) as part of this work, matching the
     project's dependency-declaration style in `pyproject.toml`'s `[project.dependencies]`.
3. **`PostFetcher` / `InstagramPostFetcher`**:
   - `.fetch(shared_url)` tries Instagram's tokenless oEmbed endpoint first.
     `TODO: exact oEmbed request/response shape (URL, whether caption is a discrete JSON field or
     only present inside the embed html blockquote fragment) is unverified — the brief flags this
     needs a live validation spike against a real public post before the implementation is locked
     (brief OPEN_QUESTIONS). Do not hardcode field assumptions without that spike.`
   - If oEmbed doesn't yield caption text, fall back to fetching the public post page and
     extracting caption/description (e.g. `og:description` meta tag) from the HTML.
   - Unauthenticated only — no login, no cookies, no session reuse — per ADR 0005 scope.
   - Injectable `httpx.Client(timeout=10.0)` constructor param, mirroring
     `GooglePlacesResolver.__init__`, so tests can inject a fake client (see `tests.md`).
   - All failure modes (deleted post / 404, rate limit / 429, network error, now-private account /
     empty or unexpected response) must be caught inside `fetch()` and returned as
     `(None, StageError(stage="fetch", item=shared_url, error=...))` — never raised (AC4). This
     differs from `GooglePlacesResolver.resolve`, which is allowed to raise for the pipeline to
     catch; `PostFetcher.fetch` must not raise, since fetch failures are expected and routine
     (deleted posts, rate limits) rather than exceptional.
4. **Pipeline wiring (`pipeline.py`)**:
   - Add `seen_links: set[str] | None = None` and `known_places: set[str] | None = None` params to
     `run()`. Neither is read from or written to disk by this package — the caller (host project or
     the user's own agent script) owns persistence entirely (AC5, and the "No database in this
     repo" hard constraint).
   - **Primary dedup**: before extraction, filter out any message whose `shared_url` is already in
     `seen_links`. Filtered messages must not reach `post_fetcher.fetch()` or the LLM extractor at
     all — this is a pre-fetch/pre-extract skip, not a post-hoc filter (AC5's wording: "skipped
     before fetch/extract").
   - For remaining messages with a `shared_url` that looks like an Instagram post/reel link, call
     `post_fetcher.fetch(shared_url)` and merge the returned caption text into what reaches
     `build_user_prompt`, alongside any DM-recorded `share_title`/`text` (AC3).
     `TODO: decide whether fetched caption text overwrites/extends the existing share_title field
     on NormalizedMessage, or whether NormalizedMessage needs a new field (e.g.
     fetched_caption: str | None). Not specified by the brief — document the choice in code once
     made, and update models.py + prompts.py consistently.`
   - URL-pattern/shortcode detection: use the shortcode-parsing pattern in socialConnector's
     `InstagramResolver.extract_shortcode_from_url` (`utils.py`) purely as a **reference
     pattern to reimplement**, not as an import — placeExtractor must not depend on
     socialConnector (ADR 0002 keeps the core package's dependency surface self-contained;
     socialConnector's Graph API mechanism is explicitly not reusable here per the brief).
   - **Secondary dedup**: after resolution, filter out any resolved place already represented in
     `known_places` (AC5).
     `TODO: brief says "a candidate already in known_places is skipped at/after resolution" but
     doesn't specify the matching key — candidate.name (raw, as extracted) vs. resolved_name vs.
     place_id. Decide and document during implementation; consider case/whitespace normalization
     for name-based matching.`
5. **Prompt delimiting**: fetched caption text is untrusted input exactly like `text`/`share_title`
   today (CLAUDE.md hard constraint: "Message text is untrusted input — always delimit it in LLM
   prompts"). Extend `extraction/prompts.py`'s `build_user_prompt` to render it through the same
   `escape()` + `<message ...>` fencing used for existing fields — do not introduce a new unescaped
   text path.
6. **Category coverage (AC6)**: `SYSTEM_PROMPT` in `extraction/prompts.py` already lists "beach,
   viewpoint" among visitable place types. Confirm the existing example list adequately covers "any
   visitable location type (place, bay, beach, natural spot, viewpoint, etc.)" and extend the
   example list minimally (e.g. add "bay", "natural spot") if it doesn't already read as
   open-ended enough for the LLM to generalize.
7. **No trending/"highly searched" feature (AC7)**: explicitly do not add any popularity, ranking,
   or frequency-counting logic to `models.py`, `pipeline.py`, or the prompt. This is a hard
   exclusion, not a "not yet" — do not scaffold for it either.

## Data Contract Dependencies

No database, no schema (see `database.md`). This lane depends only on the existing Pydantic
contract in `models.py`, unchanged:
- `NormalizedMessage` (`conversation`, `sender`, `sent_at`, `text`, `shared_url`, `share_title`) —
  both `InstagramJsonParser` and the new `InstagramHtmlParser` must produce this exact shape (AC1).
  Possible field addition here per the `TODO` in Business Logic item 4 (fetched caption).
- `MessageParser` protocol (`parsers/base.py`) — `InstagramHtmlParser` implements it unchanged.
- `PlaceResolver` protocol (`resolution/base.py`) — untouched by this brief.
- `StageError(stage, item, error)` — new `stage="fetch"` value is added to the existing
  `stage="parse" | "extract" | "resolve"` convention; update the docstring/comment in `models.py`
  if it enumerates allowed stage values.
- `ExtractionResult` / `RunStats` — untouched structurally; `RunStats` gains no new fields (AC7
  guards against scope creep here specifically).

## Auth and Permissions

No auth in this library. The fetch stage is deliberately unauthenticated by design — that is the
entire point of the ADR 0005 exception (public-content-only, no login, no session, no cookies). No
new secrets or env vars are needed for oEmbed/public-page fetch (it's tokenless); do not add an
Instagram API key to `config.py`'s `Settings` for this feature. Existing secrets
(`ANTHROPIC_API_KEY`/`GEMINI_API_KEY`, `GOOGLE_PLACES_API_KEY`) are unaffected.

## Acceptance Criteria

- AC1: `InstagramHtmlParser` implements `MessageParser` and parses Instagram's official HTML
  export into the same `NormalizedMessage` fields `InstagramJsonParser` produces for equivalent
  data (`conversation`, `sender`, `sent_at`, `text`, `shared_url`, `share_title`).
- AC2: Turkish-character encoding in the HTML export is verified independently via a dedicated
  fixture test with Turkish text, not assumed to share the JSON export's latin-1/UTF-8 mojibake
  bug.
- AC3: For messages with a `shared_url` pointing to a public Instagram post/reel, the new fetch
  stage retrieves caption/description text via unauthenticated HTTP (oEmbed first, public-page
  fetch as fallback) and that text reaches the existing extraction prompt alongside any
  DM-recorded `share_title`.
- AC4: Fetch failures (deleted post, rate limit, network error, now-private account) are captured
  as non-fatal `StageError`s with `stage="fetch"` and never abort the run.
- AC5: `pipeline.run()` accepts optional `seen_links: set[str]` and `known_places: set[str]`;
  messages whose `shared_url` is already in `seen_links` are skipped before fetch/extract; a
  candidate already represented in `known_places` is skipped at/after resolution. Neither is read
  from or written to disk by placeExtractor itself.
- AC6: Extracted places may be any visitable location type (place, bay, beach, natural spot,
  viewpoint, etc.) — the prompt's example list in `extraction/prompts.py` reflects this.
- AC7: No "highly searched location" / trending feature is added anywhere in this change.

## Out of Scope

- Private-account / authenticated Playwright-session fetching (deferred; friend's account is
  currently public).
- "Highly searched location" / trending feature (AC7).
- Multi-user auth or permissions.
- MD-format export parsing.
- Persistent storage of seen-links/known-places inside placeExtractor.
- FastAPI service-wrapper (`service/`) changes — untouched by this brief, including the existing
  unrelated review-tool SPA/DB from `Plans/review-frontend-rules/`.
- Deciding `__main__.py` CLI flags for a seen-links/known-places file path — brief leaves this
  unspecified (see status.md Open Items); do not add CLI flags speculatively without a decision.
