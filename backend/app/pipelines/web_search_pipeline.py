"""Web search & grounded AI synthesis pipeline (Tavily -> Gemini)."""

from app.schemas.search_schema import SearchRequest, SearchResponse
from app.services.gemini_service import GeminiService
from app.services.tavily_service import TavilyService


async def run_web_search(
    request: SearchRequest,
    tavily: TavilyService | None = None,
    gemini: GeminiService | None = None,
) -> SearchResponse:
    """Retrieve live web results via Tavily and generate a grounded answer via Gemini."""
    search_service = tavily or TavilyService()
    results = await search_service.search(
        query=request.query,
        max_results=request.max_results,
        search_depth=request.search_depth,
    )

    ai_service = gemini or GeminiService()
    answer = await ai_service.generate_grounded_answer(
        query=request.query,
        sources=results,
    )

    return SearchResponse(
        query=request.query,
        search_depth=request.search_depth,
        total_results=len(results),
        answer=answer,
        model=ai_service.model,
        results=results,
    )
