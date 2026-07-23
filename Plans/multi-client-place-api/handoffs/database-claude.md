Lane out of scope — no handoff needed.

Rationale (see `Plans/multi-client-place-api/database.md`): API keys live in env vars,
rate-limit counters are in-memory, and the oEmbed cache is in-memory. No schema change,
no migration file. The existing SQLite schema (`jobs`, `review_drafts`, `rules`) is untouched.

Two acceptance criteria still belong to this lane and are verified by the backend implementer:
- AC-DB1: the service starts and operates with no migration run as part of this feature.
- AC-DB2: the existing migration history is unmodified.
