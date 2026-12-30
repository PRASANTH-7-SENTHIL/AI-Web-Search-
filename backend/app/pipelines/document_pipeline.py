"""Documentation Search & Personal Library RAG pipeline (reuses Phase 4 services)."""

import hashlib
import uuid
from typing import List, Optional

from app.config import settings
from app.core.chunking import TextChunk, chunk_document
from app.core.vector_store import get_vector_store
from app.database.firebase import get_library_store
from app.pipelines.retrieval_pipeline import run_retrieval_qa
from app.services.document_service import (
    DocumentExtractionError,
    extract_document_bytes,
)
from app.services.embedding_service import EmbeddingService
from app.services.gemini_service import GeminiService


def _make_doc_id(user_id: str, data: bytes) -> str:
    digest = hashlib.sha256(f"{user_id}:".encode("utf-8") + data).hexdigest()[:16]
    return f"doc_{digest}"


async def ingest_document(
    *,
    user_id: str,
    filename: str,
    content_type: str,
    data: bytes,
    embedder: Optional[EmbeddingService] = None,
    vector_store=None,
    library_store=None,
    force_reprocess: bool = False,
) -> dict:
    """Validate, extract (page-aware), chunk, embed, index, and record library metadata."""
    lstore = library_store or get_library_store()
    vstore = vector_store or get_vector_store()
    embed_svc = embedder or EmbeddingService()

    doc_id = _make_doc_id(user_id, data)
    file_id = f"file_{uuid.uuid4().hex[:12]}"

    # Avoid duplicate indexing unless explicitly reprocessing
    if not force_reprocess and vstore.document_exists(user_id=user_id, document_id=doc_id):
        existing = lstore.get_file_by_document_id(user_id=user_id, document_id=doc_id)
        if existing:
            return {**existing, "duplicate_skipped": True}

    try:
        extracted = extract_document_bytes(filename=filename, content_type=content_type, data=data)
    except DocumentExtractionError as exc:
        failed_record = lstore.save_file(
            user_id=user_id,
            file_id=file_id,
            metadata={
                "fileName": filename,
                "fileType": filename.rsplit(".", 1)[-1].upper() if "." in filename else "FILE",
                "fileSize": len(data),
                "processingStatus": "failed",
                "documentId": doc_id,
                "chunkCount": 0,
                "processingError": str(exc),
                "pageCount": 0,
            },
            raw_bytes=data,
        )
        raise DocumentExtractionError(f"{exc} (fileId={failed_record['fileId']})", code=exc.code) from exc

    # Build page-aware chunks preserving page_number in ChromaDB metadata
    all_chunks: List[TextChunk] = []
    for page in extracted.pages:
        page_chunks = chunk_document(
            page.text,
            user_id=user_id,
            document_id=doc_id,
            source_url=f"library://{extracted.filename}#page={page.page_number}",
            page_title=extracted.filename,
            content_type=extracted.file_type.lower(),
            page_number=page.page_number,
            chunk_size_tokens=settings.chunk_size_tokens,
            overlap_tokens=settings.chunk_overlap_tokens,
        )
        all_chunks.extend(page_chunks)

    embeddings = await embed_svc.embed_documents([c.text for c in all_chunks])
    if force_reprocess:
        vstore.delete_by_document(user_id=user_id, document_id=doc_id)
    indexed_count = vstore.upsert_chunks(all_chunks, embeddings)

    record = lstore.save_file(
        user_id=user_id,
        file_id=file_id,
        metadata={
            "fileName": extracted.filename,
            "fileType": extracted.file_type,
            "fileSize": extracted.fileSize if hasattr(extracted, "fileSize") else extracted.file_size,
            "processingStatus": "indexed",
            "documentId": doc_id,
            "chunkCount": indexed_count,
            "processingError": None,
            "pageCount": extracted.total_pages,
        },
        raw_bytes=data,
    )
    return {**record, "duplicate_skipped": False}


async def ask_document(
    *,
    user_id: str,
    document_id: str,
    question: str,
    embedder: Optional[EmbeddingService] = None,
    vector_store=None,
    gemini: Optional[GeminiService] = None,
    library_store=None,
) -> dict:
    """Answer a question strictly from the authenticated user's indexed document with page citations."""
    lstore = library_store or get_library_store()
    record = lstore.get_file_by_document_id(user_id=user_id, document_id=document_id)
    if not record:
        return {"found": False}

    qa = await run_retrieval_qa(
        user_id=user_id,
        question=question,
        document_id=document_id,
        embedding_service=embedder,
        vector_store=vector_store,
        gemini_service=gemini,
    )
    return {
        "found": True,
        "documentId": document_id,
        "fileName": record.get("fileName"),
        "fileType": record.get("fileType"),
        **qa,
    }


def delete_document_and_vectors(
    *,
    user_id: str,
    document_id: str,
    vector_store=None,
    library_store=None,
) -> bool:
    """Remove a document's ChromaDB chunks and its library metadata."""
    lstore = library_store or get_library_store()
    vstore = vector_store or get_vector_store()
    record = lstore.get_file_by_document_id(user_id=user_id, document_id=document_id)
    if not record:
        return False
    vstore.delete_by_document(user_id=user_id, document_id=document_id)
    return lstore.delete_file(user_id=user_id, file_id=record["fileId"])


def delete_library_file_and_vectors(
    *,
    user_id: str,
    file_id: str,
    vector_store=None,
    library_store=None,
) -> bool:
    """Remove a library file record and clean up its associated ChromaDB vectors."""
    lstore = library_store or get_library_store()
    vstore = vector_store or get_vector_store()
    record = lstore.get_file(user_id=user_id, file_id=file_id)
    if not record:
        return False
    doc_id = record.get("documentId") or ""
    if doc_id:
        vstore.delete_by_document(user_id=user_id, document_id=doc_id)
    return lstore.delete_file(user_id=user_id, file_id=file_id)
