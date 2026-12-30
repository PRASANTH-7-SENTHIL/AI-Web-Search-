"""URL research pipeline: validate -> crawl -> clean & chunk -> embed -> ChromaDB -> QA & delete."""

import hashlib
import uuid
from typing import Optional

from app.config import settings
from app.core.chunking import chunk_document
from app.core.vector_store import get_vector_store
from app.database.firebase import get_session_store
from app.pipelines.retrieval_pipeline import run_retrieval_qa
from app.services.crawler_service import CrawlerService
from app.services.embedding_service import EmbeddingService
from app.services.gemini_service import GeminiService


def _make_document_id(user_id: str, url: str) -> str:
    return "doc_" + hashlib.sha256(f"{user_id}:{url}".encode("utf-8")).hexdigest()[:16]


async def index_website_url(
    *,
    user_id: str,
    url: str,
    session_id: Optional[str] = None,
    crawler: Optional[CrawlerService] = None,
    embedder: Optional[EmbeddingService] = None,
    vector_store=None,
    session_store=None,
) -> dict:
    """Validate, crawl, chunk, embed, and index a webpage under the authenticated user."""
    sid = session_id or f"sess_{uuid.uuid4().hex[:12]}"
    crawl_svc = crawler or CrawlerService()
    embed_svc = embedder or EmbeddingService()
    vstore = vector_store or get_vector_store()
    sstore = session_store or get_session_store()

    page = await crawl_svc.crawl_url(url)
    doc_id = _make_document_id(user_id, page.canonical_url)

    # Prevent duplicate document indexing for the same user
    if vstore.document_exists(user_id=user_id, document_id=doc_id):
        meta = sstore.save_session(
            user_id=user_id,
            session_id=sid,
            metadata={
                "source_url": page.canonical_url,
                "page_title": page.title,
                "document_id": doc_id,
                "status": "indexed",
                "extractor": page.extractor,
                "chunk_count": 0,
                "duplicate_skipped": True,
            },
        )
        return meta

    chunks = chunk_document(
        page.content,
        user_id=user_id,
        document_id=doc_id,
        source_url=page.canonical_url,
        page_title=page.title,
        session_id=sid,
        content_type=page.content_type,
        chunk_size_tokens=settings.chunk_size_tokens,
        overlap_tokens=settings.chunk_overlap_tokens,
    )

    embeddings = await embed_svc.embed_documents([c.text for c in chunks])
    indexed_count = vstore.upsert_chunks(chunks, embeddings)

    return sstore.save_session(
        user_id=user_id,
        session_id=sid,
        metadata={
            "source_url": page.canonical_url,
            "page_title": page.title,
            "description": page.description,
            "headings_count": len(page.headings),
            "document_id": doc_id,
            "status": "indexed",
            "extractor": page.extractor,
            "chunk_count": indexed_count,
            "duplicate_skipped": False,
        },
    )


async def ask_research_session(
    *,
    user_id: str,
    session_id: str,
    question: str,
    embedder: Optional[EmbeddingService] = None,
    vector_store=None,
    gemini: Optional[GeminiService] = None,
    session_store=None,
) -> dict:
    """Answer a question strictly from the user's indexed research session."""
    sstore = session_store or get_session_store()
    session = sstore.get_session(user_id=user_id, session_id=session_id)
    if not session:
        return {"found": False}

    qa = await run_retrieval_qa(
        user_id=user_id,
        question=question,
        session_id=session_id,
        document_id=session.get("document_id", ""),
        embedding_service=embedder,
        vector_store=vector_store,
        gemini_service=gemini,
    )
    return {
        "found": True,
        "session_id": session_id,
        "source_url": session.get("source_url"),
        "page_title": session.get("page_title"),
        **qa,
    }


def delete_research_session(
    *,
    user_id: str,
    session_id: str,
    vector_store=None,
    session_store=None,
) -> bool:
    """Delete a user's research session metadata and all associated vector chunks."""
    sstore = session_store or get_session_store()
    vstore = vector_store or get_vector_store()
    session = sstore.get_session(user_id=user_id, session_id=session_id)
    if not session:
        return False
    vstore.delete_by_session(user_id=user_id, session_id=session_id)
    return sstore.delete_session(user_id=user_id, session_id=session_id)
