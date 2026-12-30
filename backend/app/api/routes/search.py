"""Web search endpoint connected to Tavily."""

from fastapi import APIRouter

from app.pipelines.web_search_pipeline import run_web_search
from app.schemas.search_schema import SearchRequest, SearchResponse

router = APIRouter()


@router.post("/search", response_model=SearchResponse, summary="Run live web search via Tavily")
async def search_web(request: SearchRequest) -> SearchResponse:
    return await run_web_search(request)
