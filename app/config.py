from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv


load_dotenv()


def _csv(value: str | None, default: list[str]) -> list[str]:
    if not value:
        return default
    return [item.strip() for item in value.split(",") if item.strip()]


class Settings:
    app_name: str = "Job Finder Agent"
    app_version: str = "0.2.0"

    def __init__(self) -> None:
        self.environment = os.getenv("APP_ENV", "development")
        self.api_key = os.getenv("JOBFINDER_API_KEY")
        self.cors_origins = _csv(os.getenv("CORS_ORIGINS"), ["http://localhost:3000", "http://127.0.0.1:3000"])
        self.provider = os.getenv("JOB_PROVIDER", "sample").lower()
        self.database_path = Path(os.getenv("DATABASE_PATH", "jobfinder.db"))
        self.request_timeout_seconds = float(os.getenv("REQUEST_TIMEOUT_SECONDS", "10"))
        self.rate_limit_per_minute = int(os.getenv("RATE_LIMIT_PER_MINUTE", "60"))
        self.remotive_base_url = os.getenv("REMOTIVE_BASE_URL", "https://remotive.com/api/remote-jobs")
        self.gemini_api_key = os.getenv("GEMINI_API_KEY")
        self.gemini_model = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")
        self.enable_gemini_rerank = os.getenv("ENABLE_GEMINI_RERANK", "false").lower() == "true"


@lru_cache
def get_settings() -> Settings:
    return Settings()
