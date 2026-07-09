# Contributing

## Setup

```bash
python -m venv .venv && .venv/Scripts/activate   # Windows
pip install -e ".[dev]"
playwright install chromium   # once, for the browser E2E tests
```

## Tests

```bash
pytest            # all tests are offline: LLM, Places, and caption-fetch calls are mocked
ruff check .      # matches CI — covers src/, tests/, and service/
```

Never commit real Instagram exports — synthetic fixtures only (`tests/fixtures/`).

## Style

- Python 3.12, pydantic v2, type hints everywhere.
- Ruff for lint/format (config in `pyproject.toml`).
- Every external call: try/except + `StageError`, never an unhandled crash mid-run.
