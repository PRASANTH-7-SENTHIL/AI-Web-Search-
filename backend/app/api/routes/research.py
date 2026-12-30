"""Authenticated URL research endpoints: index, status, ask, delete."""

from fastapi import APIRouter, Depends, HTTPException, status

from app.database.firebase import AuthenticatedUser, get_authenticated_user, get_session_store
from app.pipelines.url_research_pipeline import (
    ask_research_session,
    delete_research_session,
    index_website_url,
)
from app.schemas.search_schema import ResearchAskRequest, UrlResearchRequest
from app.services.crawler_service import CrawlError

router = APIRouter(prefix="/research")


@router.post("/url", summary="Validate, crawl, embed, and index a website URL")
async def research_url(
    request: UrlResearchRequest,
    user: AuthenticatedUser = Depends(get_authenticated_user),
):
    try:
        metadata = await index_website_url(
            user_id=user.uid,
            url=request.url,
            session_id=request.session_id,
        )
        return metadata
    except CrawlError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/history", summary="List all research sessions for the authenticated user")
async def get_research_history(user: AuthenticatedUser = Depends(get_authenticated_user)):
    store = get_session_store()
    return {"sessions": store.list_sessions(user_id=user.uid)}


@router.get("/{session_id}", summary="Get research session status and metadata")
async def get_research_status(
    session_id: str,
    user: AuthenticatedUser = Depends(get_authenticated_user),
):
    store = get_session_store()
    record = store.get_session(user_id=user.uid, session_id=session_id)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research session not found.",
        )
    return record


@router.post("/ask", summary="Ask a question about an indexed research session")
async def research_ask(
    request: ResearchAskRequest,
    user: AuthenticatedUser = Depends(get_authenticated_user),
):
    result = await ask_research_session(
        user_id=user.uid,
        session_id=request.session_id,
        question=request.question,
    )
    if not result.get("found"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research session not found.",
        )
    return result


@router.delete("/{session_id}", summary="Delete a research session and its vector chunks")
async def remove_research_session(
    session_id: str,
    user: AuthenticatedUser = Depends(get_authenticated_user),
):
    deleted = delete_research_session(user_id=user.uid, session_id=session_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research session not found.",
        )
    return {"status": "deleted", "session_id": session_id}
