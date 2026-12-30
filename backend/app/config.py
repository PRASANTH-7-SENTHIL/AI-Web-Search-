"""Application configuration using Pydantic Settings."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


class Settings(BaseSettings):
    """Environment-driven settings for the AI Web Search & Retrieval API."""

    model_config = SettingsConfigDict(
        env_file=str(_BACKEND_ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "AI Web Search & Retrieval API"
    app_version: str = "0.2.0"
    app_env: str = "development"
    api_prefix: str = "/api"
    log_level: str = "INFO"

    # Security & Limits
    frontend_url: str = "http://127.0.0.1:8080"
    allowed_origins: str = ""
    max_request_bytes: int = 1_048_576  # 1 MB default request limit
    rate_limit_requests_per_minute: int = 120
    admin_uids: str = ""  # Comma-separated Firebase UIDs with admin role

    @property
    def admin_uid_set(self) -> set[str]:
        return {item.strip() for item in self.admin_uids.split(",") if item.strip()}

    # Google Gemini (server-side only)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_embedding_model: str = "text-embedding-004"
    gemini_timeout_seconds: float = 30.0
    conversation_history_limit: int = 20

    # Tavily Search (server-side only)
    tavily_api_key: str = ""
    tavily_search_depth: str = "basic"  # "basic" or "advanced"
    tavily_max_results: int = 5

    # Firebase (server-side Admin SDK settings)
    firebase_project_id: str = ""
    firebase_credentials_path: str = ""

    # Vector store & RAG configuration
    chroma_persist_dir: str = "./data/chroma"
    chroma_collection_name: str = "ai_wsr_chunks"
    chunk_size_tokens: int = 1000
    chunk_overlap_tokens: int = 150
    min_relevance_score: float = 0.25
    crawl_timeout_seconds: float = 20.0
    max_crawl_redirects: int = 5
    max_crawl_pages_per_search: int = 3
    embedding_batch_size: int = 32
    max_upload_bytes: int = 15 * 1024 * 1024  # 15 MB upload limit

    @property
    def cors_origins(self) -> List[str]:
        origins = [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:8080",
            "http://127.0.0.1:8080",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ]
        if self.frontend_url:
            for item in self.frontend_url.split(","):
                cleaned = item.strip().rstrip("/")
                if cleaned and cleaned not in origins:
                    origins.append(cleaned)
        if self.allowed_origins:
            for item in self.allowed_origins.split(","):
                cleaned = item.strip().rstrip("/")
                if cleaned and cleaned not in origins:
                    origins.append(cleaned)
        return origins

    def integration_status(self) -> dict:
        return {
            "gemini_configured": bool(self.gemini_api_key),
            "tavily_configured": bool(self.tavily_api_key),
            "firebase_configured": bool(self.firebase_project_id or self.firebase_credentials_path),
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
