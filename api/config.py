from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    anthropic_api_key: str
    pat_encryption_key: str
    public_webhook_url: str | None = None
    anthropic_model: str = "claude-haiku-4-5-20251001"


settings = Settings()
