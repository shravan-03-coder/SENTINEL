"""Application configuration using Pydantic Settings."""
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "SENTINEL"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = "development"
    DEBUG: bool = True

    SECRET_KEY: str = "sentinel-dev-secret-key-change-in-production-64-chars-minimum-ok"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480

    DATABASE_URL: str = "sqlite:///./sentinel.db"

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000"

    MAX_UPLOAD_MB: int = 50
    DATA_STORAGE_DIR: str = "./storage"

    RATE_LIMIT_DEFAULT: str = "120/minute"
    RATE_LIMIT_AUTH: str = "30/minute"

    # Optional External LLM settings for AI Advisor
    LLM_PROVIDER: str = "none"
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"
    OPENAI_BASE_URL: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def storage_path(self) -> Path:
        p = Path(self.DATA_STORAGE_DIR).resolve()
        p.mkdir(parents=True, exist_ok=True)
        (p / "datasets").mkdir(parents=True, exist_ok=True)
        (p / "models").mkdir(parents=True, exist_ok=True)
        (p / "reports").mkdir(parents=True, exist_ok=True)
        return p


settings = Settings()
