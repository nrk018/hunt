import os
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "dev"
    app_secret: str = "change-me-to-a-long-random-secret"
    public_web_url: str = "http://localhost:3000"
    api_internal_url: str = "http://localhost:8000"

    # Supabase Postgres (production). Local docker is the fallback.
    database_url: str = "postgresql+psycopg://hunt:hunt@localhost:5433/hunt"
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_resumes_bucket: str = "resumes"

    redis_url: str = "redis://localhost:6379/0"
    resume_dir: Path = Path("./data/resumes")

    openai_api_key: str = ""
    llm_provider: str = "openai"
    langsmith_api_key: str = ""

    google_client_id: str = ""
    google_client_secret: str = ""
    resend_api_key: str = ""
    resend_from: str = "Hunt <noreply@localhost>"

    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""

    bing_search_key: str = ""
    google_cse_id: str = ""
    google_cse_key: str = ""

    access_ttl_seconds: int = 15 * 60
    refresh_ttl_seconds: int = 30 * 24 * 3600
    cookie_secure: bool = False

    @field_validator(
        "openai_api_key",
        "langsmith_api_key",
        "google_client_id",
        "google_client_secret",
        "resend_api_key",
        "razorpay_key_id",
        "razorpay_key_secret",
        "razorpay_webhook_secret",
        "bing_search_key",
        "google_cse_id",
        "google_cse_key",
        "supabase_url",
        "supabase_anon_key",
        "supabase_service_role_key",
        mode="before",
    )
    @classmethod
    def strip_secrets(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @property
    def is_dev(self) -> bool:
        return self.app_env != "prod"

    @property
    def supabase_enabled(self) -> bool:
        return bool(self.supabase_url and self.supabase_service_role_key)

    def sqlalchemy_url(self) -> str:
        url = self.database_url.strip()
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://") :]
        if url.startswith("postgresql://"):
            url = "postgresql+psycopg://" + url[len("postgresql://") :]
        if "supabase.co" in url and "sslmode=" not in url:
            url += ("&" if "?" in url else "?") + "sslmode=require"
        return url


def _export_langchain_env(settings: Settings) -> None:
    if settings.langsmith_api_key:
        os.environ.setdefault("LANGSMITH_API_KEY", settings.langsmith_api_key)
        os.environ.setdefault("LANGCHAIN_API_KEY", settings.langsmith_api_key)
        os.environ.setdefault("LANGCHAIN_TRACING_V2", "true")
        os.environ.setdefault("LANGCHAIN_PROJECT", "hunt")


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    _export_langchain_env(settings)
    return settings
