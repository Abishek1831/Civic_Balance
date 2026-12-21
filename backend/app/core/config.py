from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "CIVIC-BALANCE · WARDWISE API"
    app_version: str = "0.2.0"
    environment: Literal["development", "test", "staging", "production"] = "development"
    debug: bool = False
    api_prefix: str = "/api"

    # Database
    database_url: str = "postgresql+psycopg://wardwise:wardwise_dev_password@localhost:5432/wardwise"
    db_echo: bool = False
    db_pool_size: int = 10
    db_max_overflow: int = 20
    enable_postgis: bool = True

    # Auth & Security (override JWT_SECRET_KEY in production via env)
    jwt_secret_key: str = Field(default_factory=lambda: secrets.token_urlsafe(48))
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    # CORS
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Rate Limiting
    rate_limit_enabled: bool = True
    rate_limit_auth: str = "20/minute"
    rate_limit_default: str = "120/minute"
    rate_limit_expensive: str = "30/minute"

    # External config & dataset directories (Member 3 & Member 5 ownership)
    config_dir: Path = REPO_ROOT / "config"
    data_dir: Path = REPO_ROOT / "data"

    # Seed settings — MUST remain disabled automatically in production
    allow_demo_seed: bool = False
    demo_user_password: str = ""

    # Simulation / scoring cache versioning
    simulation_model_version: str = "m2-ref-sim-0.1.0"
    grid_version: str = "m5-ref-grid-0.1.0"
    optimizer_model_version: str = "m2-ref-ortools-0.1.0"
    default_design_event_id: str = "monsoon-50yr"

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        if not isinstance(value, str):
            return value
        cleaned = value.strip()
        if cleaned.startswith("postgres://"):
            return "postgresql+psycopg://" + cleaned[len("postgres://") :]
        if cleaned.startswith("postgresql://"):
            return "postgresql+psycopg://" + cleaned[len("postgresql://") :]
        return cleaned

    @field_validator("environment", mode="before")
    @classmethod
    def normalize_env(cls, value: str) -> str:
        return value.strip().lower() if isinstance(value, str) else value

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    def validate_production_safety(self) -> None:
        if self.is_production:
            if len(self.jwt_secret_key) < 32 or "change-me" in self.jwt_secret_key.lower():
                raise ValueError("JWT_SECRET_KEY must be a strong secret (>=32 chars) in production.")
            if "*" in self.cors_origin_list:
                raise ValueError("Wildcard CORS origins are forbidden in production.")
            if self.allow_demo_seed:
                raise ValueError("ALLOW_DEMO_SEED must not be enabled in production.")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.validate_production_safety()
    return settings
