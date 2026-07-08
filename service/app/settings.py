from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class ServiceSettings(BaseSettings):
    """Settings for the optional service wrapper."""

    review_db_path: Path = Field(default=Path("service/data/review.db"))
    upload_dir: Path = Field(default=Path("service/data/uploads"))
    static_dir: Path = Field(default=Path("service/static"))
    service_max_upload_mb: int = Field(default=50)

    model_config = SettingsConfigDict(env_prefix="PLACE_EXTRACTOR_SERVICE_")
