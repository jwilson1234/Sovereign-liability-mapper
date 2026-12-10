"""Settings loaded from .env. Secrets never appear in logs or reprs."""

from __future__ import annotations

from datetime import date
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RAW = DATA / "raw"
CACHE = DATA / "cache"
EVAL = ROOT / "eval"
RUNS = ROOT / "runs"

# Backtest cutoffs. Senegal: Reuters first reported the audit findings on 2024-09-26,
# so the backtest may only read documents published before that date.
SENEGAL_CUTOFF = date(2024, 9, 26)
# Ghana: restructuring launched December 2022; the stack is reconstructed as of end-2022.
GHANA_AS_OF = date(2022, 12, 31)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "slm"
    postgres_user: str = "slm"
    postgres_password: SecretStr = SecretStr("")

    anthropic_api_key: SecretStr = SecretStr("")
    anthropic_base_url: str = Field(
        default="https://api.anthropic.com", validation_alias="SLM_ANTHROPIC_BASE_URL"
    )
    llm_model: str = "claude-sonnet-5-5"
    llm_budget_usd: float = 3.0
    # USD per million tokens, used for the cost log and the budget guard.
    llm_price_in: float = 3.0
    llm_price_out: float = 15.0

    @property
    def database_url(self) -> str:
        pw = self.postgres_password.get_secret_value()
        auth = quote_plus(self.postgres_user) + (f":{quote_plus(pw)}" if pw else "")
        return f"postgresql://{auth}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
