from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = Field(alias="DATABASE_URL")
    openai_api_key: str = Field(alias="OPENAI_API_KEY")

    langfuse_public_key: str | None = Field(default=None, alias="LANGFUSE_PUBLIC_KEY")
    langfuse_secret_key: str | None = Field(default=None, alias="LANGFUSE_SECRET_KEY")
    langfuse_host: str = Field(default="https://cloud.langfuse.com", alias="LANGFUSE_HOST")

    storage_dir: Path = Field(default=Path("./storage/invoices"), alias="STORAGE_DIR")
    match_price_tolerance_pct: Decimal = Field(default=Decimal("2.0"), alias="MATCH_PRICE_TOLERANCE_PCT")
    match_qty_tolerance_pct: Decimal = Field(default=Decimal("0.0"), alias="MATCH_QTY_TOLERANCE_PCT")
    auto_approve_max_amount: Decimal = Field(default=Decimal("10000.00"), alias="AUTO_APPROVE_MAX_AMOUNT")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    @property
    def sync_database_url(self) -> str:
        """Synchronous URL for Alembic (swaps asyncpg driver for psycopg2)."""
        return self.database_url.replace("+asyncpg", "+psycopg2")


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    return settings
