"""Conversational chat & Server-Sent Events (SSE) streaming endpoints."""

import json
from typing import AsyncGenerator

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from app.schemas.chat_schema import AIChatResponse, ChatRequest
from app.services.gemini_service import (
    ExternalServiceError,
    GROUNDED_SYSTEM_INSTRUCTION,
    GeminiService,
    RateLimitError,
    ServiceConfigurationError,
)
from app.services.tavily_service import TavilyService

router = APIRouter()


def _sse_event(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@router.post("/chat", response_model=AIChatResponse, summary="Contextual multi-turn AI chat")
async def chat_endpoint(request: ChatRequest) -> AIChatResponse:
    service = GeminiService()
    turns = [
        {"role": m.role, "content": m.content}
        for m in request.messages
        if m.role in {"user", "assistant"}
    ]
    latest = turns[-1]["content"] if turns else ""
    history = turns[:-1] if len(turns) > 1 else []
    sources = []

    if request.use_web_search and latest:
        tavily = TavilyService()
        sources = await tavily.search(query=latest, max_results=5)
        answer = await service.generate_grounded_answer(query=latest, sources=sources, history=history)
    else:
        answer = await service.generate_text(prompt=latest, history=history)

    return AIChatResponse(
        answer=answer,
        model=service.model,
        mode=request.mode,
        session_id=request.session_id,
        history_used=len(service._sanitize_history(history)),
        sources=[s.model_dump() for s in sources],
    )


@router.post("/chat/stream", summary="Stream Gemini response over Server-Sent Events (SSE)")
async def chat_stream_endpoint(http_request: Request, request: ChatRequest) -> StreamingResponse:
    service = GeminiService()
    turns = [
        {"role": m.role, "content": m.content}
        for m in request.messages
        if m.role in {"user", "assistant"}
    ]
    latest = turns[-1]["content"] if turns else ""
    history = turns[:-1] if len(turns) > 1 else []

    async def event_generator() -> AsyncGenerator[str, None]:
        sources = []
        prompt_to_send = latest
        system_instruction = None

        try:
            if request.use_web_search and latest:
                tavily = TavilyService()
                sources = await tavily.search(query=latest, max_results=5)
                prompt_to_send = service.build_grounded_prompt(query=latest, sources=sources)
                system_instruction = GROUNDED_SYSTEM_INSTRUCTION
                yield _sse_event("sources", {"sources": [s.model_dump() for s in sources]})

            async for chunk in service.stream_text(
                prompt=prompt_to_send,
                system_instruction=system_instruction,
                history=history,
            ):
                if await http_request.is_disconnected():
                    break
                yield _sse_event("token", {"text": chunk})

            yield _sse_event(
                "done",
                {
                    "status": "completed",
                    "model": service.model,
                    "sources": [s.model_dump() for s in sources],
                },
            )
        except (ServiceConfigurationError, RateLimitError, ExternalServiceError) as exc:
            yield _sse_event("error", {"error": type(exc).__name__, "detail": str(exc)})
        except Exception:
            yield _sse_event("error", {"error": "stream_error", "detail": "Streaming interrupted."})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
