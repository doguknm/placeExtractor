# Architecture

**Status: core library implemented** (`src/place_extractor/`), including HTML/Markdown DM ingestion and public caption fetching (`Plans/instagram-dm-place-extraction/`); the optional service wrapper exists as the review tool (`service/`, see `Plans/review-frontend-rules/` and `Plans/review-list-management/` for its list-management features — search/sort/filter, include/delete). Source of truth for original scope and stages: `Plans/instagram-export-ingestion.md`.

## System boundaries

placeExtractor is a **stateless transformation system**: file in, structured records out.

```
┌──────────────────────── place_extractor (pip package) ───────────────────────┐
│                                                                              │
│  parsers/           fetching/          extraction/        resolution/       │
│  MessageParser ──►  PostFetcher   ──►  LLMExtractor  ──►  PlaceResolver ──► │
│  (instagram_json,   (instagram_post:   (Claude,           (google_places,   │
│   instagram_html,    public oEmbed      pluggable)         pluggable)       │
│   instagram_md)      captions, ADR 5)                          │            │
│                          pipeline.py orchestrates              ▼ models     │
│      dedup: seen_links skip before fetch; place_id      ExtractionResult    │
│      dedup after resolve (stateless, caller-owned)                          │
└──────────────────────────────────────────────────────────────────────────────┘
          ▲                                                        │
          │ export file                                            ▼ JSON
   ┌──────┴───────┐                                     ┌──────────────────┐
   │ optional     │                                     │ host project     │
   │ FastAPI      │                                     │ (dailyPlace-     │
   │ service/     │                                     │  Planner, …)     │
   └──────────────┘                                     │ owns storage     │
                                                        └──────────────────┘
```

## Key decisions (ADRs in `docs/adr/`)

1. **File-based ingestion** — Instagram data export, not Graph API or scraping.
2. **Library core + optional service** — hosts import the package or call HTTP.
3. **Host-owned storage** — no database in this system; output is a versioned Pydantic contract.
4. **LLM extraction + pluggable Places resolution** — LLM finds candidate mentions, a `PlaceResolver` (Google Places default) confirms them into canonical `place_id`s.
5. **Public caption fetch exception** — captions of public posts shared in DMs are fetched anonymously via tokenless oEmbed (page-metadata fallback); the only live-network step, narrowly scoped, never authenticated.

## Extension points

- `parsers.base.MessageParser` — add WhatsApp/Telegram export parsers, or a future Graph API adapter.
- `fetching.base.PostFetcher` — swap or extend the shared-post caption fetcher (other platforms, future authenticated adapter behind a new ADR).
- `resolution.base.PlaceResolver` — swap Google Places for OSM/Foursquare.
- `extraction.providers.LLMClient` — provider routed by `llm_model` prefix (`gemini/*` → Gemini, else Anthropic); each client maps its SDK's transient errors to a shared `RetryableLLMError` so batching/retry/parsing in `LLMExtractor` stay provider-agnostic. Prompt contracts live in `extraction/prompts.py`.

## Error philosophy

Per-item failures never abort a run: every stage records `StageError` entries and continues (carried over from the originating myProjectTeam plan). External calls retry ≤3 with exponential backoff; non-retryable errors propagate to the error list, not as exceptions.
