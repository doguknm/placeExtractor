# ADR 0002 — Library core + optional FastAPI service wrapper

**Status:** Accepted (user decision, 2026-07-06)

## Context

The system must serve dailyPlacePlanner now and unrelated future projects later. A monolithic service forces HTTP integration everywhere; a bare library forces every consumer to build its own endpoints.

## Decision

Core logic ships as a pip-installable package (`place_extractor`) with no web-framework or DB dependencies. A thin FastAPI wrapper lives in `service/` for consumers that prefer HTTP (upload → job → result). The wrapper depends on the package; never the reverse.

## Consequences

- dailyPlacePlanner (Python/FastAPI) imports the package directly inside its own `packages/instagram` router.
- Non-Python or remote consumers use the service.
- Two thin layers to maintain instead of one fat one; service is deferred until the core is validated (plan Step 7).
