"""Hybrid retrieval fusion: combines semantic similarity with lexical keyword overlap & reranking."""

import hashlib
import re
from typing import List, Set

from app.core.vector_store import RetrievedChunk

_WORD_RE = re.compile(r"[a-zA-Z0-9_]{2,}")
_STOPWORDS: Set[str] = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
    "have", "has", "had", "not", "but", "what", "how", "why", "who", "when",
    "where", "about", "into", "over", "after", "your", "their", "they", "them",
}


def tokenize(text: str) -> Set[str]:
    return {w.lower() for w in _WORD_RE.findall(text or "") if w.lower() not in _STOPWORDS}


def keyword_overlap_score(query: str, text: str) -> float:
    q_tokens = tokenize(query)
    if not q_tokens:
        return 0.0
    t_tokens = tokenize(text)
    if not t_tokens:
        return 0.0
    return len(q_tokens & t_tokens) / len(q_tokens)


def hybrid_rerank(
    query: str,
    chunks: List[RetrievedChunk],
    *,
    semantic_weight: float = 0.65,
    keyword_weight: float = 0.35,
    min_score: float = 0.15,
    top_k: int = 6,
    max_total_chars: int = 12000,
) -> List[RetrievedChunk]:
    """Deduplicate chunks, compute hybrid score, filter by relevance, and compress to budget."""
    seen_hashes: Set[str] = set()
    scored: List[RetrievedChunk] = []

    for chunk in chunks:
        norm_hash = hashlib.sha256(chunk.text.strip().lower().encode("utf-8")).hexdigest()[:16]
        if norm_hash in seen_hashes:
            continue
        seen_hashes.add(norm_hash)

        kw_score = keyword_overlap_score(query, chunk.text)
        combined = round((semantic_weight * float(chunk.score)) + (keyword_weight * kw_score), 4)
        if combined >= min_score:
            scored.append(
                RetrievedChunk(
                    chunk_id=chunk.chunk_id,
                    text=chunk.text,
                    score=combined,
                    metadata=chunk.metadata,
                )
            )

    scored.sort(key=lambda c: c.score, reverse=True)

    compressed: List[RetrievedChunk] = []
    used_chars = 0
    for chunk in scored[:top_k]:
        if compressed and used_chars + len(chunk.text) > max_total_chars:
            break
        compressed.append(chunk)
        used_chars += len(chunk.text)
    return compressed
