"""Reusable Tavily web search service built on the official tavily-python SDK."""

import asyncio
from typing import List, Optional

from tavily import TavilyClient

from app.config import settings
from app.core.logging import get_logger
from app.schemas.search_schema import SourceResult
from app.services.gemini_service import ExternalServiceError, ServiceConfigurationError

logger = get_logger(__name__)


class TavilyService:
    """Wrapper around the official Tavily Python SDK."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        default_depth: Optional[str] = None,
        timeout_seconds: float = 20.0,
    ) -> None:
        self.api_key = api_key if api_key is not None else settings.tavily_api_key
        self.default_depth = default_depth or settings.tavily_search_depth
        self.timeout_seconds = timeout_seconds
        self._client: Optional[TavilyClient] = None

    def _get_client(self) -> TavilyClient:
        if not self.api_key:
            raise ServiceConfigurationError("Tavily API key is not configured on the server.")
        if self._client is None:
            self._client = TavilyClient(api_key=self.api_key)
        return self._client

    async def search(
        self,
        query: str,
        max_results: int = 5,
        search_depth: Optional[str] = None,
    ) -> List[SourceResult]:
        """Search the live web and return structured source results."""
        client = self._get_client()
        depth = search_depth or self.default_depth

        def _invoke() -> dict:
            return client.search(
                query=query,
                search_depth=depth,
                max_results=max_results,
            )

        try:
            payload = await asyncio.wait_for(
                asyncio.to_thread(_invoke),
                timeout=self.timeout_seconds,
            )
        except asyncio.TimeoutError as exc:
            logger.error("Tavily search timed out after %ss", self.timeout_seconds)
            raise ExternalServiceError("Web search request timed out.") from exc
        except Exception as exc:
            logger.error("Tavily API error: %s", type(exc).__name__)
            raise ExternalServiceError("Failed to retrieve web search results.") from exc

        raw_results = payload.get("results", []) if isinstance(payload, dict) else []
        results: List[SourceResult] = []
        for item in raw_results:
            url = str(item.get("url") or "").strip()
            if not url:
                continue
            score_val = item.get("score")
            results.append(
                SourceResult(
                    title=str(item.get("title") or url),
                    url=url,
                    content=str(item.get("content") or ""),
                    score=float(score_val) if score_val is not None else None,
                )
            )
        return results
