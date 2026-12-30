"""Request and response schemas for AI generation, chat, and SSE streaming endpoints."""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


class ChatMessage(BaseModel):
    role: Literal["user", "assistant", "system"]
    content: str = Field(..., min_length=1, max_length=8000)

    @field_validator("content")
    @classmethod
    def strip_content(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message content cannot be blank.")
        return cleaned


class AIGenerateRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=8000)
    system_instruction: Optional[str] = Field(default=None, max_length=2000)
    temperature: float = Field(default=0.3, ge=0.0, le=2.0)

    @field_validator("prompt")
    @classmethod
    def strip_prompt(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Prompt cannot be blank.")
        return cleaned


class AIGenerateResponse(BaseModel):
    answer: str
    model: str


class ChatRequest(BaseModel):
    messages: List[ChatMessage] = Field(..., min_length=1, max_length=50)
    session_id: Optional[str] = Field(default=None, max_length=128)
    mode: Literal["web_search", "deep_research", "url_analysis", "docs_only"] = "web_search"
    use_web_search: bool = False


class AIChatResponse(BaseModel):
    answer: str
    model: str
    mode: str
    session_id: Optional[str] = None
    history_used: int
    sources: list = []


class ChatPendingResponse(BaseModel):
    status: str
    mode: str
    message_count: int
    session_id: Optional[str] = None
    message: str
