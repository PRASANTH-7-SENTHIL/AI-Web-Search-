"""Persistent ChromaDB vector database wrapper with strict per-user isolation."""

import math
from dataclasses import dataclass
from typing import Dict, List, Optional

from app.config import settings
from app.core.chunking import TextChunk
from app.core.logging import get_logger
from app.services.embedding_service import EmbeddingDimensionError

logger = get_logger(__name__)


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: str
    text: str
    score: float
    metadata: Dict[str, str | int]


def _cosine_similarity(a: List[float], b: List[float]) -> float:
    if len(a) != len(b):
        raise EmbeddingDimensionError(f"Dimension mismatch: {len(a)} vs {len(b)}")
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def _matches_filters(meta: Dict[str, str | int], user_id: str, session_id: str = "", document_id: str = "") -> bool:
    if str(meta.get("user_id") or "") != user_id:
        return False
    if session_id and str(meta.get("session_id") or "") != session_id:
        return False
    if document_id and str(meta.get("document_id") or "") != document_id:
        return False
    return True


class VectorStoreManager:
    """Manages persistent ChromaDB storage with mandatory user_id filtering on every query."""

    def __init__(
        self,
        persist_dir: Optional[str] = None,
        collection_name: Optional[str] = None,
    ) -> None:
        self.persist_dir = persist_dir or settings.chroma_persist_dir
        self.collection_name = collection_name or settings.chroma_collection_name
        self._client = None
        self._collection = None

    def _get_collection(self):
        if self._collection is not None:
            return self._collection
        try:
            import chromadb  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "chromadb is not installed. Run `pip install chromadb` to enable persistent vector storage."
            ) from exc

        self._client = chromadb.PersistentClient(path=self.persist_dir)
        self._collection = self._client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )
        return self._collection

    def _build_where(self, user_id: str, session_id: str = "", document_id: str = "") -> dict:
        if not user_id:
            raise ValueError("user_id is required for all vector store operations.")
        clauses = [{"user_id": user_id}]
        if session_id:
            clauses.append({"session_id": session_id})
        if document_id:
            clauses.append({"document_id": document_id})
        if len(clauses) == 1:
            return clauses[0]
        return {"$and": clauses}

    def document_exists(self, user_id: str, document_id: str) -> bool:
        collection = self._get_collection()
        res = collection.get(where=self._build_where(user_id=user_id, document_id=document_id), limit=1)
        return bool(res and res.get("ids"))

    def upsert_chunks(self, chunks: List[TextChunk], embeddings: List[List[float]]) -> int:
        if not chunks:
            return 0
        if len(chunks) != len(embeddings):
            raise EmbeddingDimensionError("Number of chunks must match number of embeddings.")
        collection = self._get_collection()
        collection.upsert(
            ids=[c.chunk_id for c in chunks],
            documents=[c.text for c in chunks],
            embeddings=embeddings,
            metadatas=[c.metadata.to_dict() for c in chunks],
        )
        return len(chunks)

    def similarity_search(
        self,
        query_embedding: List[float],
        *,
        user_id: str,
        top_k: int = 5,
        session_id: str = "",
        document_id: str = "",
        min_score: float = 0.0,
    ) -> List[RetrievedChunk]:
        collection = self._get_collection()
        where = self._build_where(user_id=user_id, session_id=session_id, document_id=document_id)
        res = collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            where=where,
            include=["documents", "metadatas", "distances"],
        )
        ids = (res.get("ids") or [[]])[0]
        docs = (res.get("documents") or [[]])[0]
        metas = (res.get("metadatas") or [[]])[0]
        dists = (res.get("distances") or [[]])[0]

        results: List[RetrievedChunk] = []
        for cid, doc, meta, dist in zip(ids, docs, metas, dists):
            # Chroma cosine distance = 1 - cosine_similarity
            score = round(max(0.0, 1.0 - float(dist)), 4)
            if score >= min_score:
                results.append(RetrievedChunk(chunk_id=cid, text=doc, score=score, metadata=meta or {}))
        return results

    def delete_by_document(self, user_id: str, document_id: str) -> None:
        collection = self._get_collection()
        collection.delete(where=self._build_where(user_id=user_id, document_id=document_id))

    def delete_by_session(self, user_id: str, session_id: str) -> None:
        collection = self._get_collection()
        collection.delete(where=self._build_where(user_id=user_id, session_id=session_id))


class InMemoryVectorStore:
    """Fast, isolated in-memory vector store implementing the same API for unit tests."""

    def __init__(self) -> None:
        self._records: Dict[str, tuple[str, List[float], Dict[str, str | int]]] = {}

    def document_exists(self, user_id: str, document_id: str) -> bool:
        if not user_id:
            raise ValueError("user_id is required.")
        return any(
            _matches_filters(meta, user_id=user_id, document_id=document_id)
            for _, _, meta in self._records.values()
        )

    def upsert_chunks(self, chunks: List[TextChunk], embeddings: List[List[float]]) -> int:
        if len(chunks) != len(embeddings):
            raise EmbeddingDimensionError("Number of chunks must match number of embeddings.")
        for chunk, vec in zip(chunks, embeddings):
            self._records[chunk.chunk_id] = (chunk.text, vec, chunk.metadata.to_dict())
        return len(chunks)

    def similarity_search(
        self,
        query_embedding: List[float],
        *,
        user_id: str,
        top_k: int = 5,
        session_id: str = "",
        document_id: str = "",
        min_score: float = 0.0,
    ) -> List[RetrievedChunk]:
        if not user_id:
            raise ValueError("user_id is required for retrieval.")
        scored: List[RetrievedChunk] = []
        for cid, (text, vec, meta) in self._records.items():
            if not _matches_filters(meta, user_id=user_id, session_id=session_id, document_id=document_id):
                continue
            score = round(_cosine_similarity(query_embedding, vec), 4)
            if score >= min_score:
                scored.append(RetrievedChunk(chunk_id=cid, text=text, score=score, metadata=meta))
        scored.sort(key=lambda r: r.score, reverse=True)
        return scored[:top_k]

    def delete_by_document(self, user_id: str, document_id: str) -> None:
        to_delete = [
            cid
            for cid, (_, _, meta) in self._records.items()
            if _matches_filters(meta, user_id=user_id, document_id=document_id)
        ]
        for cid in to_delete:
            del self._records[cid]

    def delete_by_session(self, user_id: str, session_id: str) -> None:
        to_delete = [
            cid
            for cid, (_, _, meta) in self._records.items()
            if _matches_filters(meta, user_id=user_id, session_id=session_id)
        ]
        for cid in to_delete:
            del self._records[cid]


# Shared singleton for persistent runtime usage
_default_vector_store = VectorStoreManager()


def get_vector_store() -> VectorStoreManager:
    return _default_vector_store
