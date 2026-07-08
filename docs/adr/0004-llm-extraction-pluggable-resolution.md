# ADR 0004 — LLM extraction + pluggable Places resolution

**Status:** Accepted (user decision, 2026-07-06)

## Context

Place mentions appear as shared post/reel links, captions, and free text (often Turkish). Regex/heuristics miss free-text mentions; a bare LLM invents non-canonical place names (the hallucination problem noted in dailyPlacePlanner's social-trip-store research — Mindtrip solves it with NER over a POI knowledge base).

## Decision

Two stages: an LLM extracts `PlaceCandidate`s (name, keywords, user comment, confidence) from delimited, untrusted message text; a `PlaceResolver` (Google Places Text Search by default, protocol-based and swappable) confirms candidates into canonical `place_id`s. Unresolved candidates are kept with `place_id=None` for host-side review.

## Consequences

- Canonical IDs align directly with dailyPlacePlanner's `place` table.
- Needs two API keys (LLM + Places); all calls batched/retried, mocked in tests.
- KeyBERT from the originating plan is dropped — the LLM already returns keywords in one pass.
