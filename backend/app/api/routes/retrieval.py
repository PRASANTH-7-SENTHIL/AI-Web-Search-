"""Authenticated semantic retrieval query endpoint."""

from fastapi import APIRouter, Depends

from app.database.firebase import AuthenticatedUser, get_authenticated_user
from app.pipelines.retrieval_pipeline import retrieve_relevant_chunks
from app.schemas.search_schema import (
    RetrievalChunkResponse,
    RetrievalQueryRequest,
    RetrievalQueryResponse,
)

router = APIRouter(prefix="/retrieval")


@router.post("/query", response_model=RetrievalQueryResponse, summary="Retrieve relevant chunks for an authorized user")
async def query_retrieval(
    request: RetrievalQueryRequest,
    user: AuthenticatedUser = Depends(get_authenticated_user),
) -> RetrievalQueryResponse:
    chunks = await retrieve_relevant_chunks(
        user_id=user.uid,
        query=request.query,
        top_k=request.top_k,
        session_id=request.session_id or "",
        document_id=request.document_id or "",
        min_score=request.min_score,
    )
    return RetrievalQueryResponse(
        query=request.query,
        total_results=len(chunks),
        chunks=[
            RetrievalChunkResponse(
                chunk_id=c.chunk_id,
                text=c.text,
                score=c.score,
                metadata=c.metadata,
            )
            for c in chunks
        ],
    )
