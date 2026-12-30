"""Request and response schemas for web search and URL research endpoints."""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from app.core.url_validator import validate_public_url


class SourceResult(BaseModel):
    title: str
    url: str
    content: str
    score: Optional[float] = None


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000, description="Search query text.")
    max_results: int = Field(default=5, ge=1, le=20)
    search_depth: Literal["basic", "advanced"] = Field(default="basic")

    @field_validator("query")
    @classmethod
    def strip_query(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Search query cannot be blank.")
        return cleaned


class SearchResponse(BaseModel):
    query: str
    search_depth: str
    total_results: int
    answer: Optional[str] = None
    model: Optional[str] = None
    results: List[SourceResult] = []


class UrlResearchRequest(BaseModel):
    url: str = Field(..., min_length=8, max_length=2048, description="Public HTTP(S) URL to research.")
    session_id: Optional[str] = Field(default=None, max_length=128)

    @field_validator("url")
    @classmethod
    def check_safe_url(cls, value: str) -> str:
        return validate_public_url(value)


class ResearchAskRequest(BaseModel):
    session_id: str = Field(..., min_length=1, max_length=128)
    question: str = Field(..., min_length=1, max_length=2000)

    @field_validator("question", "session_id")
    @classmethod
    def strip_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned


class PipelineStatusResponse(BaseModel):
    status: str
    endpoint: str
    message: str
    validated_input: dict


class RetrievalQueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)
    session_id: Optional[str] = Field(default=None, max_length=128)
    document_id: Optional[str] = Field(default=None, max_length=128)
    min_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)


class RetrievalChunkResponse(BaseModel):
    chunk_id: str
    text: str
    score: float
    metadata: dict


class RetrievalQueryResponse(BaseModel):
    query: str
    total_results: int
    chunks: List[RetrievalChunkResponse] = []
