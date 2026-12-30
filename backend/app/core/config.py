"""Environment-driven application configuration."""

import os
from dataclasses import dataclass, field
from typing import List

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


def _parse_csv(value: str, fallback: List[str]) -> List[str]:
    if not value:
        return fallback
    items = [item.strip() for item in value.split(",") if item.strip()]
    return items or fallback


@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv("APP_NAME", "AI Web Search & Retrieval API")
    app_version: str = os.getenv("APP_VERSION", "0.1.0")
    app_env: str = os.getenv("APP_ENV", "development")
    api_prefix: str = os.getenv("API_PREFIX", "/api")
    log_level: str = os.getenv("LOG_LEVEL", "INFO")

    # CORS
    cors_origins: List[str] = field(
        default_factory=lambda: _parse_csv(
            os.getenv("ALLOWED_ORIGINS", ""),
            [
                "http://localhost:5173",
                "http://127.0.0.1:5173",
                "http://localhost:8080",
                "http://127.0.0.1:8080",
                "http://localhost:3000",
                "http://127.0.0.1:3000",
            ],
        )
    )

    # External API keys (kept strictly server-side)
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
    gemini_embedding_model: str = os.getenv("GEMINI_EMBEDDING_MODEL", "text-embedding-004")
    tavily_api_key: str = os.getenv("TAVILY_API_KEY", "")

    # Vector database
    chroma_persist_dir: str = os.getenv("CHROMA_PERSIST_DIR", "./data/chroma")

    # Firebase Admin
    firebase_credentials_path: str = os.getenv("FIREBASE_CREDENTIALS_PATH", "")
    firebase_project_id: str = os.getenv("FIREBASE_PROJECT_ID", "")

    def integration_status(self) -> dict:
        return {
            "gemini_configured": bool(self.gemini_api_key),
            "tavily_configured": bool(self.tavily_api_key),
            "firebase_configured": bool(self.firebase_credentials_path or self.firebase_project_id),
            "chroma_persist_dir": self.chroma_persist_dir,
        }


settings = Settings()
