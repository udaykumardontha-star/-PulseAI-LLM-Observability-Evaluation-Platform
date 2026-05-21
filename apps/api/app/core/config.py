from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "PulseAI"
    environment: str = "development"
    database_url: str = Field(
        default="postgresql+psycopg://pulseai:pulseai@localhost:5432/pulseai",
        alias="DATABASE_URL",
    )
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")
    pulseai_api_key: str = Field(default="dev-key", alias="PULSEAI_API_KEY")
    claude_api_key: str | None = Field(default=None, alias="CLAUDE_API_KEY")
    slack_webhook_url: str | None = Field(default=None, alias="SLACK_WEBHOOK_URL")
    smtp_host: str | None = Field(default=None, alias="SMTP_HOST")
    smtp_port: int = Field(default=587, alias="SMTP_PORT")
    smtp_user: str | None = Field(default=None, alias="SMTP_USER")
    smtp_password: str | None = Field(default=None, alias="SMTP_PASSWORD")
    alert_email_to: str | None = Field(default=None, alias="ALERT_EMAIL_TO")


@lru_cache
def get_settings() -> Settings:
    return Settings()
