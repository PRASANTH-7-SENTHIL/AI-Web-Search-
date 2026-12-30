"""Text cleaning and sentence-aware chunking with heading preservation & metadata."""

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional

CHARS_PER_TOKEN_ESTIMATE = 4

_REPEATED_WHITESPACE = re.compile(r"[ \t]+")
_MULTI_NEWLINES = re.compile(r"\n{3,}")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class ChunkMetadata:
    user_id: str
    document_id: str
    source_url: str
    page_title: str
    chunk_index: int
    created_at: str
    content_type: str = "webpage"
    heading_context: str = ""
    session_id: str = ""
    page_number: Optional[int] = None

    def to_dict(self) -> Dict[str, str | int]:
        data: Dict[str, str | int] = {
            "user_id": self.user_id,
            "document_id": self.document_id,
            "source_url": self.source_url,
            "page_title": self.page_title,
            "chunk_index": self.chunk_index,
            "created_at": self.created_at,
            "content_type": self.content_type,
            "heading_context": self.heading_context,
            "session_id": self.session_id,
        }
        if self.page_number is not None:
            data["page_number"] = self.page_number
        return data


@dataclass(frozen=True)
class TextChunk:
    chunk_id: str
    text: str
    metadata: ChunkMetadata
    token_estimate: int = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "token_estimate", max(1, len(self.text) // CHARS_PER_TOKEN_ESTIMATE))


def clean_extracted_text(raw_text: str) -> str:
    """Normalize extracted webpage text and remove repeated blank/whitespace noise."""
    if not raw_text:
        return ""
    lines = []
    seen_short_lines = set()
    for line in raw_text.replace("\r\n", "\n").replace("\r", "\n").splitlines():
        normalized = _REPEATED_WHITESPACE.sub(" ", line).strip()
        if not normalized:
            lines.append("")
            continue
        # Remove exact repeated short boilerplate lines (e.g. repeated nav links)
        if len(normalized) < 40 and not normalized.startswith("#"):
            key = normalized.lower()
            if key in seen_short_lines:
                continue
            seen_short_lines.add(key)
        lines.append(normalized)
    cleaned = "\n".join(lines)
    return _MULTI_NEWLINES.sub("\n\n", cleaned).strip()


def make_chunk_id(document_id: str, chunk_index: int, text: str) -> str:
    digest = hashlib.sha256(f"{document_id}:{chunk_index}:{text[:120]}".encode("utf-8")).hexdigest()[:16]
    return f"{document_id}_c{chunk_index}_{digest}"


def chunk_document(
    text: str,
    *,
    user_id: str,
    document_id: str,
    source_url: str,
    page_title: str,
    session_id: str = "",
    content_type: str = "webpage",
    page_number: Optional[int] = None,
    chunk_size_tokens: int = 1000,
    overlap_tokens: int = 150,
    created_at: Optional[str] = None,
) -> List[TextChunk]:
    """Split cleaned text into overlapping sentence-aware chunks with heading context."""
    if chunk_size_tokens <= 0:
        raise ValueError("chunk_size_tokens must be positive.")
    if overlap_tokens < 0 or overlap_tokens >= chunk_size_tokens:
        raise ValueError("overlap_tokens must be non-negative and less than chunk_size_tokens.")

    cleaned = clean_extracted_text(text)
    if not cleaned:
        return []

    max_chars = chunk_size_tokens * CHARS_PER_TOKEN_ESTIMATE
    overlap_chars = overlap_tokens * CHARS_PER_TOKEN_ESTIMATE
    timestamp = created_at or datetime.now(timezone.utc).isoformat()

    # Build segments keeping track of active markdown heading context
    segments: List[tuple[str, str]] = []  # (heading, sentence)
    current_heading = ""
    for block in cleaned.split("\n\n"):
        block = block.strip()
        if not block:
            continue
        if block.startswith("#"):
            current_heading = block.lstrip("#").strip()
            segments.append((current_heading, block))
            continue
        for sentence in _SENTENCE_SPLIT.split(block):
            sent = sentence.strip()
            if sent:
                segments.append((current_heading, sent))

    chunks: List[TextChunk] = []
    buffer_parts: List[str] = []
    buffer_len = 0
    buffer_heading = ""
    chunk_index = 0

    def _flush() -> None:
        nonlocal chunk_index
        body = " ".join(buffer_parts).strip()
        if not body:
            return
        full_text = f"[{buffer_heading}]\n{body}" if buffer_heading and not body.startswith("#") else body
        cid = make_chunk_id(document_id, chunk_index, full_text)
        chunks.append(
            TextChunk(
                chunk_id=cid,
                text=full_text,
                metadata=ChunkMetadata(
                    user_id=user_id,
                    document_id=document_id,
                    source_url=source_url,
                    page_title=page_title,
                    chunk_index=chunk_index,
                    created_at=timestamp,
                    content_type=content_type,
                    heading_context=buffer_heading,
                    session_id=session_id,
                    page_number=page_number,
                ),
            )
        )
        chunk_index += 1

    for heading, sent in segments:
        if not buffer_parts:
            buffer_heading = heading
        projected = buffer_len + len(sent) + (1 if buffer_parts else 0)
        if buffer_parts and projected > max_chars:
            _flush()
            # Keep sentence overlap from the tail of the previous buffer
            overlap_parts: List[str] = []
            overlap_len = 0
            for prev in reversed(buffer_parts):
                if overlap_len + len(prev) > overlap_chars and overlap_parts:
                    break
                overlap_parts.insert(0, prev)
                overlap_len += len(prev) + 1
            buffer_parts = overlap_parts
            buffer_len = sum(len(p) for p in buffer_parts) + max(0, len(buffer_parts) - 1)
            buffer_heading = heading or buffer_heading

        buffer_parts.append(sent)
        buffer_len += len(sent) + (1 if len(buffer_parts) > 1 else 0)

    if buffer_parts:
        _flush()

    return chunks
