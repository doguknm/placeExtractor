from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All secrets come from the environment (or .env). Never hardcode or log them."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    anthropic_api_key: str | None = None
    gemini_api_key: str | None = None
    google_places_api_key: str | None = None

    # Provider routing by prefix: "gemini/<model>" → Gemini, anything else → Anthropic.
    llm_model: str = "claude-sonnet-5"
    # Hard cap on thinking + answer combined (adaptive-thinking models spend
    # thinking tokens inside this budget) — keep headroom above the JSON answer.
    llm_max_tokens: int = 8192
    llm_max_retries: int = 3
    llm_batch_size: int = 40  # messages per extraction call

    places_language: str = "tr"
    places_region: str = "TR"
