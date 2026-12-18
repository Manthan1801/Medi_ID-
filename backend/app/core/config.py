from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    medi_id_env: str = "development"
    # Defaults to async SQLite for zero-setup local dev; set postgresql+asyncpg://... for Docker Postgres or Supabase
    database_url: str = "sqlite+aiosqlite:///./medi_id_dev.db"

    jwt_secret_key: str = "medi-id-local-dev-secret-change-in-production-64chars-min-key"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 480

    # Optional Supabase Cloud drop-in settings
    supabase_url: str = ""
    supabase_publishable_key: str = ""
    supabase_service_role_key: str = ""

    private_storage_dir: str = "./backend/storage_private"

    # AI / OCR configuration
    medi_id_device: str = "auto"  # auto | gpu | cpu
    ai_service_url: str = ""      # Empty = call local ai-service engine in-process via async worker pool
    ocr_max_upload_mb: int = 10
    ocr_max_workers: int = 4
    gemini_api_key: str = ""
    gemini_vision_model: str = "gemini-4-hydrogen"

    public_app_url: str = "http://localhost:5173"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Optional SMTP email delivery for patient bill/QR links
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def storage_root(self) -> Path:
        p = Path(self.private_storage_dir).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p


@lru_cache
def get_settings() -> Settings:
    return Settings()
