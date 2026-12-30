"""Direct Google Gemini AI generation & multi-turn chat endpoints."""

from fastapi import APIRouter

from app.schemas.chat_schema import (
    AIChatResponse,
    AIGenerateRequest,
    AIGenerateResponse,
    ChatRequest,
)
from app.services.gemini_service import GeminiService
from app.services.tavily_service import TavilyService

router = APIRouter(prefix="/ai")


@router.post("/generate", response_model=AIGenerateResponse, summary="Generate text with Gemini")
async def ai_generate(request: AIGenerateRequest) -> AIGenerateResponse:
    service = GeminiService()
    answer = await service.generate_text(
        prompt=request.prompt,
        system_instruction=request.system_instruction,
        temperature=request.temperature,
    )
    return AIGenerateResponse(answer=answer, model=service.model)


@router.post("/chat", response_model=AIChatResponse, summary="Multi-turn contextual Gemini chat")
async def ai_chat(request: ChatRequest) -> AIChatResponse:
    service = GeminiService()
    user_and_assistant = [
        {"role": m.role, "content": m.content}
        for m in request.messages
        if m.role in {"user", "assistant"}
    ]
    if not user_and_assistant:
        return AIChatResponse(
            answer="Please provide a user message to start the conversation.",
            model=service.model,
            mode=request.mode,
            session_id=request.session_id,
            history_used=0,
            sources=[],
        )

    latest = user_and_assistant[-1]["content"]
    history = user_and_assistant[:-1]
    sources = []

    if request.use_web_search:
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
