"""Shared schemas prepared for upcoming search, URL, and document endpoints."""

from typing import List, Optional
from pydantic import BaseModel, Field, HttpUrl


class SourceCitation(BaseModel):
    title: str
    url: str
    snippet: Optional[str] = None


class WebSearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    mode: str = Field(default="web_search")
    max_results: int = Field(default=5, ge=1, le=20)


class UrlResearchRequest(BaseModel):
    url: HttpUrl
    question: Optional[str] = Field(default=None, max_length=2000)


class SearchResponse(BaseModel):
    answer: str
    sources: List[SourceCitation] = []
