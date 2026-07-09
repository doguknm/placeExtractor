# placeExtractor

Reusable system that turns a social-media message-history export (Instagram DM export first) into structured, canonical **place records** that any host project can store and build on — recommendations, trip planning, search.

**Status: core library + review service implemented**, including HTML/Markdown DM-export ingestion, public caption fetching (`Plans/instagram-dm-place-extraction/`), and review-table list management — filter/sort/search, per-row include/delete, bulk delete (`Plans/review-list-management/`). Smoke-tested end-to-end against a real 830-message DM export: 134 candidates extracted, 117 resolved (100% resolution rate). Original plan: `Plans/instagram-export-ingestion.md`.

## Usage

```bash
pip install -e .            # or add as a dependency in the host project
# env: ANTHROPIC_API_KEY, GOOGLE_PLACES_API_KEY (or a .env file)

# CLI — accepts a JSON export (zip/dir), a single official HTML message file,
# or a single Markdown-converted DM transcript
python -m place_extractor path/to/instagram-export.zip --city Istanbul --out result.json
python -m place_extractor path/to/message_1.html --seen-links seen.json
python -m place_extractor path/to/aysemMessages.md --seen-links seen.json

# Library
from place_extractor import run
result = run(Path("export.zip"), city_hint="Istanbul")   # → ExtractionResult
```

`--seen-links seen.json` skips post links examined in earlier runs and appends the newly
examined ones back to the file (the file is plain JSON, owned by you — the library itself
stays stateless). Within a run, results are deduplicated by Google `place_id`, so two
different links pointing at the same place produce one record. Shared public post captions
are fetched anonymously via oEmbed to enrich extraction (ADR 0005); fetch failures are
non-fatal and the run falls back to export text. Expect a small fraction (~5% in testing,
mostly 400/403 responses) of anonymous oEmbed calls to fail under sequential load —
by design, this never aborts the run.

### LLM provider choice

Extraction runs on Claude by default. The provider is routed by the `LLM_MODEL`
prefix (same convention as myProjectTeam's dispatcher):

| `LLM_MODEL` | Provider | Key env var | Install |
|---|---|---|---|
| `claude-sonnet-5` (default), `claude-*` | Anthropic | `ANTHROPIC_API_KEY` | included |
| `gemini/gemini-2.5-flash`, `gemini/*` | Google Gemini | `GEMINI_API_KEY` | `pip install "place-extractor[gemini]"` |

Same prompt, retry, and output contract either way — a cheap fast model is enough
for this extraction task.

Tests run fully offline (LLM and Places mocked):

```bash
pip install -e ".[dev]"
playwright install chromium   # once, for the browser E2E tests
pytest                        # unit + integration + browser E2E
```

### Review service (upload → review → rules UI)

```bash
python -m uvicorn service.app.main:app --port 8000
# open http://localhost:8000 — Upload/Status, Review Drafts, and Extraction Rules tabs
```

Upload accepts `.zip`, `.html`/`.htm`, or `.md` export files. The Review Drafts table
supports free-text search, click-to-sort columns, a per-row checkbox (checked = included
in the approved export), a per-row delete icon, and a "Delete Checked Rows" bulk action.
Deleted rows are soft-deleted (recoverable for 24h, then hard-purged) — never silently
lost, but also never left in the export.

The service keeps a local SQLite store strictly for review-tooling data (jobs, review
sessions, edit history, rules) per the ADR 0003 addendum; the approved batch is handed
over as a downloaded `ExtractionResult` JSON, never stored long-term.

## What it does

```
Instagram data export (messages.json / HTML)
        │  parse
        ▼
NormalizedMessage[]           ← shared post/reel links, captions, free text
        │  LLM extraction
        ▼
PlaceCandidate[]              ← candidate place mentions with context keywords
        │  resolve (Google Places by default, pluggable)
        ▼
ResolvedPlace[]               ← canonical place_id, name, category, location,
                                keywords, source message, confidence
```

The output is a JSON/Pydantic contract. **placeExtractor does not own a database** — each consumer maps `ResolvedPlace` records into its own schema (see `docs/integration-dailyplaceplanner.md` once written).

## Form

- **Core**: pip-installable Python package `place_extractor` — parser, extractor, resolver, pipeline. No DB, no web framework.
- **Service (optional)**: thin FastAPI wrapper for projects that prefer HTTP integration — upload an export file, poll a job, fetch results.

## Design decisions

See `docs/adr/` for the reasoning:

1. File-based export ingestion (no Graph API, no scraping)
2. Library core + optional service wrapper
3. Host projects own storage
4. LLM extraction + pluggable Places resolution
5. Narrow exception: unauthenticated fetch of public post captions (oEmbed)

## Consumers

| Project | Integration |
|---|---|
| dailyPlacePlanner | Replaces the `packages/instagram` 501 stub; maps output into its existing `place` tables + embedding pipeline |
| (future) | Any project needing places from chat exports |
