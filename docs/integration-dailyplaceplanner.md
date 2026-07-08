# Integrating placeExtractor into dailyPlacePlanner

Step 6 of `Plans/instagram-export-ingestion.md`. This is a guide — the actual changes
happen in the dailyPlacePlanner repo as a separate task.

## What gets replaced

`dailyPlacePlanner/packages/instagram/router.py` is currently a stub returning HTTP 501.
It becomes the import endpoint.

## Endpoint

```python
# packages/instagram/router.py
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import APIRouter, UploadFile
from place_extractor import Settings, run

router = APIRouter(prefix="/instagram")


@router.post("/import")
async def import_export(file: UploadFile, city: str | None = None):
    with TemporaryDirectory() as tmp:
        export = Path(tmp) / (file.filename or "export.zip")
        export.write_bytes(await file.read())
        result = run(export, city_hint=city, settings=Settings())
    imported = await _store(result)          # mapping below
    return {"imported": imported, "stats": result.stats, "errors": len(result.errors)}
```

Notes:
- Cap the upload size (Instagram exports with media can be GBs; message-only exports are MBs —
  tell users to select only "Messages" when requesting the export).
- `run()` is synchronous and makes LLM + Places calls; for large exports move it onto the
  existing Celery worker and return a job id instead.
- Add `place-extractor` to `requirements.txt` (editable path install during development:
  `-e ../placeExtractor`).

## Mapping `ResolvedPlace` → dailyPlacePlanner schema

dailyPlacePlanner's canonical `place` table keys on Google `place_id`
(per the social-trip-store research decision). The mapping:

| ResolvedPlace field | dailyPlacePlanner target |
|---|---|
| `place_id` | `place.place_id` (PK) — upsert, do not duplicate |
| `resolved_name` / `address` / `lat` / `lng` | `place` columns (enrich further via existing `places_proxy` details endpoint if needed) |
| `candidate.keywords` + `candidate.user_comment` | text blob → existing **translate-first embedding pipeline** (Turkish → English → embed) → pgvector |
| `candidate.category_hint` | `place.category` (normalize against existing category set) |
| `candidate.source.shared_url` | provenance column / dedupe key for re-imports |
| `resolution_confidence` | store; surface low-confidence (< 0.5) records for user review instead of silent insert |
| `place_id is None` records | do not insert into `place`; queue for manual review UI |

Idempotency on re-import: skip records whose `candidate.source.shared_url` was already
imported; else upsert on `place_id`.

## Env vars (dailyPlacePlanner side)

`ANTHROPIC_API_KEY` (new) and `GOOGLE_PLACES_API_KEY` (already exists for places_proxy —
place-extractor reads its own var; set both to the same key or alias in config).
Alternatively set `LLM_MODEL=gemini/<model>` + `GEMINI_API_KEY` to run extraction on
Gemini (`pip install "place-extractor[gemini]"`).
