"""Monitoring, Admin Analytics (RBAC-protected), and User Feedback endpoints."""

from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.config import settings
from app.core.monitoring import get_monitor
from app.database.firebase import (
    AuthenticatedUser,
    get_authenticated_user,
    get_chat_store,
    get_feedback_store,
    get_library_store,
    get_profile_store,
    get_session_store,
    require_admin_user,
)

router = APIRouter()


class FeedbackSubmitRequest(BaseModel):
    type: Literal["rating", "incorrect_result", "bug_report", "suggestion"] = "rating"
    rating: Optional[int] = Field(default=None, ge=1, le=5)
    description: str = Field(..., min_length=1, max_length=2000)
    relatedId: str = Field(default="", max_length=128)


class FeedbackStatusUpdate(BaseModel):
    status: Literal["open", "in_review", "resolved", "dismissed"]


@router.get("/health/detailed", tags=["Health"], summary="Detailed readiness & uptime check")
async def detailed_health():
    monitor = get_monitor()
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
        "uptime_seconds": monitor.uptime_seconds,
        "components": {
            **settings.integration_status(),
            "chroma_persist_dir": settings.chroma_persist_dir,
        },
    }


@router.get("/admin/analytics", tags=["Admin"], summary="Admin-only real usage & system analytics")
async def admin_analytics(admin: AuthenticatedUser = Depends(require_admin_user)):
    monitor = get_monitor()
    profiles = get_profile_store()._profiles
    chats = get_chat_store()._chats
    sessions = get_session_store()._memory
    files = get_library_store()._files
    feedback = get_feedback_store().list_all()

    failed_docs = sum(1 for f in files.values() if f.get("processingStatus") == "failed")
    indexed_docs = sum(1 for f in files.values() if f.get("processingStatus") == "indexed")

    return {
        "requested_by_admin_uid": admin.uid,
        "totals": {
            "registered_users": len(profiles),
            "conversations": len(chats),
            "research_sessions": len(sessions),
            "uploaded_documents": len(files),
            "indexed_documents": indexed_docs,
            "failed_documents": failed_docs,
            "feedback_items": len(feedback),
        },
        "telemetry": monitor.snapshot(),
    }


@router.get("/admin/errors", tags=["Admin"], summary="Admin-only recent sanitized backend errors")
async def admin_errors(admin: AuthenticatedUser = Depends(require_admin_user)):
    return {"errors": get_monitor().list_errors(limit=50)}


@router.post("/feedback", status_code=status.HTTP_201_CREATED, tags=["Feedback"], summary="Submit user feedback")
async def submit_feedback(
    request: FeedbackSubmitRequest,
    user: AuthenticatedUser = Depends(get_authenticated_user),
):
    store = get_feedback_store()
    return store.submit(
        user_id=user.uid,
        feedback_type=request.type,
        rating=request.rating,
        description=request.description,
        related_id=request.relatedId,
    )


@router.get("/feedback/me", tags=["Feedback"], summary="List feedback submitted by the authenticated user")
async def my_feedback(user: AuthenticatedUser = Depends(get_authenticated_user)):
    return {"feedback": get_feedback_store().list_for_user(user.uid)}


@router.get("/admin/feedback", tags=["Admin"], summary="Admin-only list of all feedback")
async def admin_list_feedback(admin: AuthenticatedUser = Depends(require_admin_user)):
    return {"feedback": get_feedback_store().list_all()}


@router.patch("/admin/feedback/{feedback_id}", tags=["Admin"], summary="Admin-only feedback status update")
async def admin_update_feedback(
    feedback_id: str,
    request: FeedbackStatusUpdate,
    admin: AuthenticatedUser = Depends(require_admin_user),
):
    updated = get_feedback_store().update_status(feedback_id, request.status)
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Feedback item not found.")
    return updated
