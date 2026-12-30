"""Gemini Embedding service using the official google-genai SDK."""

import asyncio
import hashlib
from typing import Dict, List, Optional

from google import genai
from google.genai import types

from app.config import settings
from app.core.logging import get_logger
from app.services.gemini_service import (
    ExternalServiceError,
    RateLimitError,
    ServiceConfigurationError,
    _is_rate_limit_error,
)

logger = get_logger(__name__)


class EmbeddingDimensionError(ValueError):
    """Raised when generated embeddings have inconsistent or mismatched dimensions."""


class EmbeddingService:
    """Generates compatible document & query embeddings using Gemini."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        batch_size: Optional[int] = None,
        timeout_seconds: Optional[float] = None,
    ) -> None:
        self.api_key = api_key if api_key is not None else settings.gemini_api_key
        self.model = model or settings.gemini_embedding_model
        self.batch_size = batch_size or settings.embedding_batch_size
        self.timeout_seconds = timeout_seconds or settings.gemini_timeout_seconds
        self._client: Optional[genai.Client] = None
        self._cache: Dict[str, List[float]] = {}

    def _get_client(self) -> genai.Client:
        if not self.api_key:
            raise ServiceConfigurationError("Gemini API key is not configured on the server.")
        if self._client is None:
            self._client = genai.Client(api_key=self.api_key)
        return self._client

    @staticmethod
    def _content_hash(text: str, task_type: str) -> str:
        return hashlib.sha256(f"{task_type}:{text}".encode("utf-8")).hexdigest()

    @staticmethod
    def verify_dimensions(embeddings: List[List[float]], expected_dim: Optional[int] = None) -> int:
        if not embeddings:
            return expected_dim or 0
        dim = expected_dim or len(embeddings[0])
        if dim == 0:
            raise EmbeddingDimensionError("Received empty embedding vector.")
        for vec in embeddings:
            if len(vec) != dim:
                raise EmbeddingDimensionError(
                    f"Embedding dimension mismatch: expected {dim}, got {len(vec)}."
                )
        return dim

    async def _embed_batch(self, texts: List[str], task_type: str) -> List[List[float]]:
        client = self._get_client()
        config = types.EmbedContentConfig(task_type=task_type)

        def _invoke() -> List[List[float]]:
            response = client.models.embed_content(
                model=self.model,
                contents=texts,
                config=config,
            )
            vectors = [list(e.values) for e in (response.embeddings or [])]
            return vectors

        try:
            vectors = await asyncio.wait_for(asyncio.to_thread(_invoke), timeout=self.timeout_seconds)
        except asyncio.TimeoutError as exc:
            raise ExternalServiceError("Embedding generation timed out.") from exc
        except Exception as exc:
            if _is_rate_limit_error(exc):
                raise RateLimitError("Embedding API rate limit or quota exceeded.") from exc
            logger.error("Gemini embedding error: %s", type(exc).__name__)
            raise ExternalServiceError("Failed to generate embeddings.") from exc

        self.verify_dimensions(vectors)
        return vectors

    async def embed_texts(self, texts: List[str], task_type: str = "RETRIEVAL_DOCUMENT") -> List[List[float]]:
        """Embed a batch of texts with deduplication caching and dimension verification."""
        if not texts:
            return []

        results: List[Optional[List[float]]] = [None] * len(texts)
        missing_indices: List[int] = []
        missing_texts: List[str] = []
        seen_in_batch: Dict[str, List[int]] = {}

        for idx, text in enumerate(texts):
            key = self._content_hash(text, task_type)
            if key in self._cache:
                results[idx] = self._cache[key]
                continue
            if key in seen_in_batch:
                seen_in_batch[key].append(idx)
                continue
            seen_in_batch[key] = [idx]
            missing_indices.append(idx)
            missing_texts.append(text)

        for start in range(0, len(missing_texts), self.batch_size):
            batch_texts = missing_texts[start : start + self.batch_size]
            batch_vectors = await self._embed_batch(batch_texts, task_type=task_type)
            for offset, vec in enumerate(batch_vectors):
                text_val = batch_texts[offset]
                key = self._content_hash(text_val, task_type)
                self._cache[key] = vec
                for target_idx in seen_in_batch[key]:
                    results[target_idx] = vec

        final_vectors = [vec for vec in results if vec is not None]
        if len(final_vectors) != len(texts):
            raise EmbeddingDimensionError("Embedding count does not match input text count.")
        self.verify_dimensions(final_vectors)
        return final_vectors

    async def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return await self.embed_texts(texts, task_type="RETRIEVAL_DOCUMENT")

    async def embed_query(self, query: str) -> List[float]:
        vectors = await self.embed_texts([query], task_type="RETRIEVAL_QUERY")
        return vectors[0]
