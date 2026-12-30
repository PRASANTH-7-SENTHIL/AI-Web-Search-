"""Authenticated Personal Library endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status

from app.database.firebase import AuthenticatedUser, get_authenticated_user, get_library_store
from app.pipelines.document_pipeline import delete_library_file_and_vectors

router = APIRouter(prefix="/library")


@router.get("", summary="List personal library files for the authenticated user")
async def list_library_files(user: AuthenticatedUser = Depends(get_authenticated_user)):
    store = get_library_store()
    return {"files": store.list_files(user_id=user.uid)}


@router.get("/{file_id}", summary="Get metadata for a single library file")
async def get_library_file(
    file_id: str,
    user: AuthenticatedUser = Depends(get_authenticated_user),
):
    store = get_library_store()
    record = store.get_file(user_id=user.uid, file_id=file_id)
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Library file not found.")
    return record


@router.delete("/{file_id}", summary="Delete a library file and clean up its vector chunks")
async def delete_library_file(
    file_id: str,
    user: AuthenticatedUser = Depends(get_authenticated_user),
):
    deleted = delete_library_file_and_vectors(user_id=user.uid, file_id=file_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Library file not found.")
    return {"status": "deleted", "fileId": file_id}
