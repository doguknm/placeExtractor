from pathlib import Path

import pytest

from place_extractor.config import Settings

FIXTURE_EXPORT = Path(__file__).parent / "fixtures" / "export"


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        anthropic_api_key="test-key",
        google_places_api_key="test-key",
        llm_batch_size=10,
    )
