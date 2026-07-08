# Frontend — Instagram DM HTML-Export Ingestion + Shared-Post Place Fetching

**Lane**: frontend
**Tool**: Antigravity (Gemini 3 Pro)
**Status**: not applicable
**Brief**: ./2026-07-08-summary.md

## Goal

Not applicable — placeExtractor ships no UI. Per ADR 0002 ("Library core + optional FastAPI service
wrapper"), the core package must not import FastAPI, and this brief adds no HTTP endpoints or
UI-facing behavior. Its outputs (a new HTML parser, a new fetch stage, and new stateless `run()`
parameters) are consumed by host projects (e.g. dailyPlacePlanner) or the package's own CLI
(`__main__.py`), not by any interface built in this repo.

Note: the repo does contain an unrelated static SPA served by `service/app` (upload/review/rules
tabs) from a separate prior feature (`Plans/review-frontend-rules/`). That frontend is untouched by
this brief; nothing in this feature adds or changes any UI surface.

## User-Facing Changes

None.

## Pages and Components

Not applicable.

## API Contracts Consumed

Not applicable — no HTTP endpoints are added or changed by this feature.

## State Management

Not applicable.

## Accessibility / Responsive Notes

Not applicable.

## Acceptance Criteria

Not applicable — no frontend ACs. See `backend.md` for the full AC list (AC1–AC7), all of which
are library-level behavior.

## Out of Scope

- Any change to the existing unrelated review-tool SPA under `service/static`.
- Adding CLI-only "UI" (flags/output formatting) for `__main__.py` beyond what already exists —
  the brief leaves this unspecified (see status.md Open Items).
