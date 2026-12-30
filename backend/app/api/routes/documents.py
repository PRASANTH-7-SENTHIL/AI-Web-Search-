"""Authenticated Documentation Search endpoints (upload, list, get, ask, delete, reprocess)."""

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel, Field

from app.database.firebase import AuthenticatedUser, get_authenticated_user, get_library_store
from app.pipelines.document_pipeline import (
    ask_document,
    delete_document_and_vectors,
    ingest_document,
)
from app.services.document_service import DocumentExtractionError, DocumentValidationError

router = APIRouter(prefix="/documents")


class DocumentAskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)


@router.post("/upload", summary="Upload, extract, embed, and index a document")
async def upload_document(
    file: UploadFile = File(...),
    user: AuthenticatedUser = Depends(get_authenticated_user),
):
    data = await file.read()
    try:
        return await ingest_document(
            user_id=user.uid,
            filename=file.filename or "",
            content_type=file.content_type or "application/octet-stream",
            data=data,
        )
    except DocumentValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except DocumentExtractionError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc


@router.get("", summary="List all indexed documents for the authenticated user")
async def list_documents(user: AuthenticatedUser = Depends(get_authenticated_user)):
    store = get_library_store()
    return {"documents": store.list_files(user_id=user.uid)}


@router.get("/{document_id}", summary="Get document metadata and processing status")
async def get_document(
    document_id: str,
    user: AuthenticatedUser = Depends(get_authenticated_user),
):
    store = get_library_store()
    record = store.get_file_by_document_id(user_id=user.uid, document_id=document_id)
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return record


@router.post("/{document_id}/ask", summary="Ask a question grounded in an indexed document")
async def ask_document_endpoint(
    document_id: str,
    request: DocumentAskRequest,
    user: AuthenticatedUser = Depends(get_authenticated_user),
):
    result = await ask_document(
        user_id=user.uid,
        document_id=document_id,
        question=request.question.strip(),
    )
    if not result.get("found"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return result


@router.delete("/{document_id}", summary="Delete a document and its ChromaDB vector chunks")
async def delete_document_endpoint(
    document_id: str,
    user: AuthenticatedUser = Depends(get_authenticated_user),
):
    deleted = delete_document_and_vectors(user_id=user.uid, document_id=document_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return {"status": "deleted", "documentId": document_id}


@router.post("/{document_id}/reprocess", summary="Re-extract and re-index a stored document")
async def reprocess_document_endpoint(
    document_id: str,
    user: AuthenticatedUser = Depends(get_authenticated_user),
):
    store = get_library_store()
    record = store.get_file_by_document_id(user_id=user.uid, document_id=document_id)
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    raw = store.get_raw_bytes(user_id=user.uid, file_id=record["fileId"])
    if raw is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Original file bytes are unavailable for reprocessing.",
        )
    try:
        return await ingest_document(
            user_id=user.uid,
            filename=record["fileName"],
            content_type="application/octet-stream",
            data=raw,
            force_reprocess=True,
        )
    except DocumentExtractionError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
