# Changelog

## [Unreleased]

- Review-table list management (`Plans/review-list-management/`): review table gains free-text search, click-to-sort columns, a per-row include/export checkbox, a per-row delete icon, and a "Delete Checked Rows" bulk action, all client-side. `ReviewDraft` gains `included`/`deleted_at` columns (additive, idempotent migration in `service/app/db.py`); new endpoints `PATCH .../review/{id}/included`, `DELETE .../review/{id}` (idempotent soft-delete), `POST .../review/bulk-delete`; `GET .../review` and approve/stats now filter out soft-deleted and excluded drafts. Soft-deleted rows are hard-purged after `SOFT_DELETE_TTL` (24h) by an extension of the existing cleanup sweep. `/ingest` and the upload UI now also accept single `.html`/`.htm`/`.md` DM export files, not just `.zip`.

- `InstagramMdParser` (`src/place_extractor/parsers/instagram_md.py`): parses a Markdown-converted Instagram DM export (a third format alongside the official JSON and HTML exports) — `## <sender>` blocks, Turkish-month timestamps, strips the poster's @handle and stray reaction artifacts out of shared-post captions. Plain UTF-8, no mojibake transform. Routed via `pipeline._parser_for()` for `.md` files.

- Instagram DM HTML-export ingestion (`Plans/instagram-dm-place-extraction/`): `InstagramHtmlParser` for single official HTML export files (UTF-8, no mojibake transform needed), `InstagramPostFetcher` fetching public post captions via tokenless oEmbed with page-metadata fallback (ADR 0005), `NormalizedMessage.fetched_caption` wired into the extraction prompt, `pipeline.run(seen_links=)` link-level dedup, and CLI `--seen-links` state-file flag.

- Removed `known_places` secondary dedup (`run()` param, `--known-places` CLI flag) — callers shipping their full known-place list with every request bloated requests for unnecessary processing. Dedup is now `seen_links` (skip already-examined links) plus the existing intra-run `place_id` dedup (two different links resolving to the same Google place yield one row); hosts upsert on their side via the documented idempotency key.

- Fix: extraction returned 0 places on claude-sonnet-5 — adaptive-thinking models prepend thinking blocks to response content and `content[0].text` crashed every batch. `AnthropicClient` now joins text blocks only; `llm_max_tokens` default raised 4096→8192 (thinking spends inside the cap). Regression test added.

- Tests lane complete: Playwright browser E2E suite (`tests/e2e/`) drives the real SPA in Chromium against a live uvicorn server (pipeline/LLM faked) — upload→status→review→edit→suggest→approve flow, failure banner, manual-rule form incl. invalid regex, Turkish-text rendering, edit persistence across reload. Fixed rules-table column misalignment (missing Status header). CI installs Chromium. 48 tests total.

- Review service backend + database lanes (`Plans/review-frontend-rules/`): `service/` FastAPI app with SQLite review-tooling store (jobs, review sessions, drafts, edit history, rules), endpoints for ingest/status/review-edit/approve/rules CRUD/LLM rule suggestion/cleanup; core gains DB-free `tagging.py` (`TaggingRule`, `apply_rules`, `build_rule_hints`) and `pipeline.run(..., rules=)`; ADR 0003 addendum scopes the store to review-tooling data. Post-review fixes: suggestion prompt includes keywords + source text, invalid LLM proposals skipped with `skipped` count, suggestion retry backoff.

- LLM provider choice: `LLM_MODEL` prefix routing (`gemini/<model>` → Google Gemini via optional `[gemini]` extra and `GEMINI_API_KEY`; default remains Anthropic). Extraction pipeline unchanged; provider clients live in `extraction/providers.py`.

- Core library implemented (plan Steps 1–6): Instagram JSON export parser (zip/dir, mojibake fix), LLM place extraction (batched, retry, injection-delimited prompts), Google Places resolver, pipeline + CLI (`python -m place_extractor`). 21 offline unit tests, ruff clean. dailyPlacePlanner integration guide in `docs/integration-dailyplaceplanner.md`.
- Project scaffolded: README, architecture, ADRs 0001–0004, and the approved plan (`Plans/instagram-export-ingestion.md`).
