Perform the **end-of-integration review** of **Stateless /extract API with API-key auth, three input types, Railway deployment** (plan slug: `extraction-api`). All lanes are reported complete — verify the integration as a whole before the feature is called done.

## Review scope (full package)
1. **Acceptance criteria** — verify every AC in `Plans/extraction-api/backend.md` (AC1–AC10). For AC7 (live Railway), confirm the `tests-e2e` status.md note rather than re-deploying.
2. **Full test suite** — run it; all tests must pass (unit + integration + existing review-service regression). Investigate and fix failures rather than waiving them.
3. **Code review** — run `/code-review` on the integration diff (changes since the plan started). Fix trivial findings directly; report the rest ranked by severity. Pay special attention to: core package not importing FastAPI; `service/api/` not importing `service/app/`; no secrets in logs/response bodies; `errors` always present in responses.
4. **Drift log** — read `Plans/extraction-api/status.md` Drift Log; confirm every drift entry (and the 4 Open Items: rate-limiting, proxy, non-Instagram URL handling, city_hint form-vs-query) was resolved or consciously accepted. Flag unresolved ones.
5. **Documentation sync** (global CLAUDE.md Maintenance Obligations): update `README.md`, `AGENTS.md`/`ARCHITECTURE.md`, `CHANGELOG.md` `[Unreleased]`, and add any new `Recurring Problems` entry this feature surfaced (e.g. Instagram anonymous-fetch 400/429 fragility). Confirm ADR 0006 is committed. Then run `/sync-docs` and `/sync-memory`.

## Inputs to read
- Brief: `Plans/extraction-api/2026-07-22-summary.md`
- All lane files: `backend.md`, `tests.md`, `frontend.md` (out of scope), `database.md` (out of scope)
- Status: `Plans/extraction-api/status.md` (verbatim)

## Output
- Findings ranked by severity (blocker / should-fix / nit), each with file:line.
- What was fixed inline vs. what needs a decision.
- Update the review row in `Plans/extraction-api/status.md` when complete.

---
_Paste into a Claude Code session at the project root once all lanes are done._
