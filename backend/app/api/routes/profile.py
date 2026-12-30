"""Authenticated User Profile management endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.database.firebase import AuthenticatedUser, get_authenticated_user, get_profile_store

router = APIRouter(prefix="/profile")


class ProfileUpdateRequest(BaseModel):
    fullName: Optional[str] = Field(default=None, min_length=1, max_length=120)
    phoneNumber: Optional[str] = Field(default=None, max_length=32)
    profileImageUrl: Optional[str] = Field(default=None, max_length=1024)


@router.get("", summary="Get or initialize the authenticated user's profile")
async def get_profile(user: AuthenticatedUser = Depends(get_authenticated_user)):
    store = get_profile_store()
    return store.get_or_create_on_login(
        uid=user.uid,
        email=user.email,
        display_name=user.name,
    )


@router.patch("", summary="Update editable profile fields for the authenticated user")
async def update_profile(
    request: ProfileUpdateRequest,
    user: AuthenticatedUser = Depends(get_authenticated_user),
):
    store = get_profile_store()
    return store.update_profile(uid=user.uid, updates=request.model_dump(exclude_none=True))


@router.delete("/avatar", summary="Remove the authenticated user's profile image")
async def remove_avatar(user: AuthenticatedUser = Depends(get_authenticated_user)):
    store = get_profile_store()
    return store.remove_avatar(uid=user.uid)
