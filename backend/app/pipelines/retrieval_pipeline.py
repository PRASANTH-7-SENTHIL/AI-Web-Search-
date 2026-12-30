"""RAG retrieval pipeline: query embedding -> user-isolated ChromaDB search -> grounded Gemini answer."""

from typing import Dict, List, Optional

from app.config import settings
from app.core.vector_store import RetrievedChunk, get_vector_store
from app.schemas.search_schema import SourceResult
from app.services.embedding_service import EmbeddingService
from app.services.gemini_service import GeminiService


def deduplicate_citations(chunks: List[RetrievedChunk]) -> List[SourceResult]:
    """Build a deduplicated list of real source citations preserving titles and URLs."""
    seen_urls: Dict[str, SourceResult] = {}
    for chunk in chunks:
        url = str(chunk.metadata.get("source_url") or "").strip()
        if not url:
            continue
        if url not in seen_urls or (chunk.score > (seen_urls[url].score or 0.0)):
            seen_urls[url] = SourceResult(
                title=str(chunk.metadata.get("page_title") or url),
                url=url,
                content=chunk.text[:400],
                score=chunk.score,
            )
    return list(seen_urls.values())


async def retrieve_relevant_chunks(
    *,
    user_id: str,
    query: str,
    top_k: int = 5,
    session_id: str = "",
    document_id: str = "",
    min_score: Optional[float] = None,
    embedding_service: Optional[EmbeddingService] = None,
    vector_store=None,
) -> List[RetrievedChunk]:
    """Embed query and perform user-isolated semantic search."""
    if not user_id:
        raise ValueError("Authenticated user_id is required for retrieval.")

    embedder = embedding_service or EmbeddingService()
    store = vector_store or get_vector_store()
    threshold = settings.min_relevance_score if min_score is None else min_score

    query_embedding = await embedder.embed_query(query)
    return store.similarity_search(
        query_embedding=query_embedding,
        user_id=user_id,
        top_k=top_k,
        session_id=session_id,
        document_id=document_id,
        min_score=threshold,
    )


async def run_retrieval_qa(
    *,
    user_id: str,
    question: str,
    session_id: str = "",
    document_id: str = "",
    top_k: int = 5,
    min_score: Optional[float] = None,
    embedding_service: Optional[EmbeddingService] = None,
    vector_store=None,
    gemini_service: Optional[GeminiService] = None,
) -> dict:
    """Full RAG QA flow returning a grounded Gemini answer and deduplicated citations."""
    chunks = await retrieve_relevant_chunks(
        user_id=user_id,
        query=question,
        top_k=top_k,
        session_id=session_id,
        document_id=document_id,
        min_score=min_score,
        embedding_service=embedding_service,
        vector_store=vector_store,
    )

    ai_service = gemini_service or GeminiService()
    citations = deduplicate_citations(chunks)

    if not chunks:
        return {
            "answer": "Insufficient indexed context was found to answer this question reliably.",
            "model": ai_service.model,
            "citations": [],
            "chunks_used": 0,
        }

    # Send full retrieved chunk text as untrusted reference evidence
    evidence_sources = [
        SourceResult(
            title=str(c.metadata.get("page_title") or c.metadata.get("source_url") or "Source"),
            url=str(c.metadata.get("source_url") or ""),
            content=c.text,
            score=c.score,
        )
        for c in chunks
    ]
    answer = await ai_service.generate_grounded_answer(query=question, sources=evidence_sources)

    return {
        "answer": answer,
        "model": ai_service.model,
        "citations": [c.model_dump() for c in citations],
        "chunks_used": len(chunks),
    }
