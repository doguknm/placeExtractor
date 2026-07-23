Lane out of scope — no handoff needed.

Hard constraint "No database in this repo" applies without exception. `/extract` is synchronous and stateless; no tables, no migrations. It must not touch the existing `review_drafts` SQLite DB.
