"""Authenticated Persistent Chat History endpoints (users/{uid}/chats/{chatId})."""

from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.database.firebase import AuthenticatedUser, get_authenticated_user, get_chat_store

router = APIRouter(prefix="/chats")


class CreateChatRequest(BaseModel):
    title: str = Field(default="New Chat", max_length=200)
    searchMode: Literal["web_search", "deep_research", "url_analysis", "docs_only"] = "web_search"


class UpdateChatRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    isPinned: Optional[bool] = None
    searchMode: Optional[Literal["web_search", "deep_research", "url_analysis", "docs_only"]] = None


class AppendMessageRequest(BaseModel):
    role: Literal["user", "assistant", "system"]
    content: str = Field(..., min_length=1, max_length=32000)
    sources: List[dict] = Field(default_factory=list)
    attachments: List[dict] = Field(default_factory=list)
    status: Literal["streaming", "completed", "error"] = "completed"


@router.get("", summary="List paginated, searchable chat history for the authenticated user")
async def list_chats(
    search: str = Query(default="", max_length=200),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: AuthenticatedUser = Depends(get_authenticated_user),
):
    store = get_chat_store()
    chats = store.list_chats(user_id=user.uid, search=search, limit=limit, offset=offset)
    return {"chats": chats, "total": len(chats), "limit": limit, "offset": offset}


@router.post("", status_code=status.HTTP_201_CREATED, summary="Create a new persistent chat")
async def create_chat(
    request: CreateChatRequest,
    user: AuthenticatedUser = Depends(get_authenticated_user),
):
    store = get_chat_store()
    return store.create_chat(
        user_id=user.uid,
        title=request.title,
        search_mode=request.searchMode,
    )


@router.get("/{chat_id}", summary="Get a chat and its messages (owner only)")
async def get_chat(
    chat_id: str,
    msg_limit: int = Query(default=100, ge=1, le=500),
    user: AuthenticatedUser = Depends(get_authenticated_user),
):
    store = get_chat_store()
    chat = store.get_chat(user_id=user.uid, chat_id=chat_id, msg_limit=msg_limit)
    if not chat:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found.")
    return chat


@router.patch("/{chat_id}", summary="Rename, pin/unpin, or update search mode for a chat")
async def update_chat(
    chat_id: str,
    request: UpdateChatRequest,
    user: AuthenticatedUser = Depends(get_authenticated_user),
):
    store = get_chat_store()
    updated = store.update_chat(
        user_id=user.uid,
        chat_id=chat_id,
        updates=request.model_dump(exclude_none=True),
    )
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found.")
    return updated


@router.delete("/{chat_id}", summary="Delete a chat and all its messages")
async def delete_chat(
    chat_id: str,
    user: AuthenticatedUser = Depends(get_authenticated_user),
):
    store = get_chat_store()
    deleted = store.delete_chat(user_id=user.uid, chat_id=chat_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found.")
    return {"status": "deleted", "chatId": chat_id}


@router.post("/{chat_id}/messages", status_code=status.HTTP_201_CREATED, summary="Append a message to a chat")
async def append_message(
    chat_id: str,
    request: AppendMessageRequest,
    user: AuthenticatedUser = Depends(get_authenticated_user),
):
    store = get_chat_store()
    msg = store.add_message(
        user_id=user.uid,
        chat_id=chat_id,
        role=request.role,
        content=request.content,
        sources=request.sources,
        attachments=request.attachments,
        status=request.status,
    )
    if not msg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found.")
    return msg
