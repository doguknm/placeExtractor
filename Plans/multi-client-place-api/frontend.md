# Frontend — Multi-client Public Place API

**Lane**: frontend
**Tool**: Antigravity (Gemini 3 Pro)
**Status**: not started
**Brief**: ./2026-07-21-summary.md

## Goal

Out of scope for this feature.

## Note for Implementer

The external "website" and "iPhone app" are clients the user will build separately and are not deliverables of this plan. No new user-facing UI is defined here.

The existing vanilla-JS SPA (`service/static/`) will break on all endpoints once the backend lane adds `X-API-Key` auth. This is a one-time maintenance fix — add the header to every `fetch` call in the SPA JS, reading the key from a `<meta name="x-api-key">` tag injected by the FastAPI server at startup (using `PLACE_EXTRACTOR_API_KEY_IOS` or `_WEB` configured locally). This change is simple enough to be done inline by the engineer implementing the backend lane and does not require a separate Antigravity handoff.

New `content_focus`, `country_hint`, and `state_hint` inputs on POST /ingest are optional parameters that the existing SPA does not need to use — defaults of `null` preserve backward-compatible behaviour on the SPA's upload form.

## Pages and Components

None.

## API Contracts Consumed

None (no new UI).

## State Management

None.

## Accessibility / Responsive Notes

None.

## Acceptance Criteria

None owned by this lane.

## Out of Scope

- Website client (external, built by host project).
- iOS app client (external, built by host project).
- Any new SPA screens, tabs, or components.
