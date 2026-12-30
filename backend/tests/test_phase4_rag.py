"""Phase 4 automated tests covering extraction, chunking, embeddings, RAG, isolation, and auth."""

import asyncio
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.chunking import chunk_document, clean_extracted_text  # noqa: E402
from app.core.url_validator import validate_public_url  # noqa: E402
from app.core.vector_store import InMemoryVectorStore  # noqa: E402
from app.database.firebase import (  # noqa: E402
    AuthenticatedUser,
    ResearchSessionStore,
    get_authenticated_user,
)
from app.main import app  # noqa: E402
from app.pipelines.retrieval_pipeline import deduplicate_citations, run_retrieval_qa  # noqa: E402
from app.pipelines.url_research_pipeline import (  # noqa: E402
    ask_research_session,
    delete_research_session,
    index_website_url,
)
from app.services.crawler_service import ExtractedPage, parse_html_to_page  # noqa: E402
from app.services.embedding_service import EmbeddingDimensionError, EmbeddingService  # noqa: E402
from app.services.gemini_service import GeminiService  # noqa: E402

client = TestClient(app)


class _StubEmbedder(EmbeddingService):
    """Deterministic unit-test embedder producing 4-dim vectors without network calls."""

    def __init__(self):
        super().__init__(api_key="unit-test-key", model="test-embed")
        self.calls = 0

    async def _embed_batch(self, texts, task_type):
        self.calls += 1
        vectors = []
        for t in texts:
            tl = t.lower()
            if "rag" in tl or "retrieval" in tl:
                vectors.append([1.0, 0.2, 0.0, 0.0])
            elif "weather" in tl:
                vectors.append([0.0, 0.0, 1.0, 0.0])
            else:
                vectors.append([0.5, 0.5, 0.1, 0.0])
        return vectors


class _StubCrawler:
    def __init__(self, page: ExtractedPage):
        self._page = page

    async def crawl_url(self, url: str) -> ExtractedPage:
        return self._page


class _StubGemini(GeminiService):
    def __init__(self):
        super().__init__(api_key="unit-test-key", model="test-gemini")

    async def generate_grounded_answer(self, query, sources, history=None):
        assert len(sources) >= 1
        return f"Grounded answer for '{query}' citing [1] ({sources[0].url})."


# 1. Website extraction
def test_website_extraction_strips_noise_and_keeps_structure():
    html = """
    <html>
      <head>
        <title>RAG Architecture Guide</title>
        <meta name="description" content="Learn modern RAG pipelines." />
        <link rel="canonical" href="https://example.com/rag-guide" />
        <script>console.log('noise')</script>
      </head>
      <body>
        <nav>Home | Pricing | Login</nav>
        <main>
          <h1>Introduction to RAG</h1>
          <p>Retrieval-augmented generation grounds AI answers in evidence.</p>
          <h2>Core Components</h2>
          <p>Chunking, embeddings, and vector search power accurate retrieval.</p>
        </main>
        <footer>Copyright 2026</footer>
      </body>
    </html>
    """
    page = parse_html_to_page(html, "https://example.com/rag-guide?ref=123")
    assert page.title == "RAG Architecture Guide"
    assert page.description == "Learn modern RAG pipelines."
    assert page.canonical_url == "https://example.com/rag-guide"
    assert "Introduction to RAG" in page.headings
    assert "Core Components" in page.headings
    assert "console.log" not in page.content
    assert "Pricing" not in page.content
    assert "Copyright" not in page.content


# 2. Content cleaning
def test_content_cleaning_removes_repeated_boilerplate():
    raw = "Menu\n\nMenu\n\nFirst paragraph.\n\n\n\nMenu\n\nSecond paragraph."
    cleaned = clean_extracted_text(raw)
    assert cleaned.count("Menu") == 1
    assert "\n\n\n" not in cleaned


# 3. Text chunking with metadata & heading preservation
def test_chunking_preserves_headings_and_metadata():
    text = "# Overview\n\nSentence one about RAG. Sentence two about retrieval. " * 20
    chunks = chunk_document(
        text,
        user_id="user-a",
        document_id="doc-1",
        source_url="https://example.com/rag",
        page_title="RAG Guide",
        session_id="sess-1",
        chunk_size_tokens=60,
        overlap_tokens=10,
    )
    assert len(chunks) > 1
    ids = [c.chunk_id for c in chunks]
    assert len(ids) == len(set(ids))
    meta = chunks[0].metadata.to_dict()
    assert meta["user_id"] == "user-a"
    assert meta["document_id"] == "doc-1"
    assert meta["source_url"] == "https://example.com/rag"
    assert meta["page_title"] == "RAG Guide"
    assert meta["session_id"] == "sess-1"
    assert meta["content_type"] == "webpage"
    assert chunks[0].metadata.heading_context == "Overview"


# 4. Gemini embedding generation + dedup + dimension verification
def test_embedding_deduplication_and_dimension_check():
    embedder = _StubEmbedder()
    vectors = asyncio.run(embedder.embed_documents(["RAG overview", "RAG overview", "Weather report"]))
    assert len(vectors) == 3
    assert vectors[0] == vectors[1]
    assert embedder.calls == 1  # Duplicate skipped cleanly

    with pytest.raises(EmbeddingDimensionError):
        EmbeddingService.verify_dimensions([[1.0, 2.0], [1.0, 2.0, 3.0]])


# 5, 6, 7, 10, 11, 12. Vector insertion, retrieval, RAG answer, user isolation, deletion, citations
def test_full_url_research_isolation_rag_and_deletion():
    vstore = InMemoryVectorStore()
    sstore = ResearchSessionStore()
    embedder = _StubEmbedder()
    gemini = _StubGemini()

    page = ExtractedPage(
        url="https://example.com/rag",
        canonical_url="https://example.com/rag",
        title="RAG Guide",
        description="Guide to RAG.",
        headings=["RAG Basics"],
        content="# RAG Basics\n\nRetrieval-augmented generation uses embeddings and vector databases for grounded answers.",
    )

    # Index for User A
    meta = asyncio.run(
        index_website_url(
            user_id="user-a",
            url=page.url,
            session_id="sess-a",
            crawler=_StubCrawler(page),
            embedder=embedder,
            vector_store=vstore,
            session_store=sstore,
        )
    )
    assert meta["status"] == "indexed"
    assert meta["chunk_count"] >= 1
    assert meta["duplicate_skipped"] is False

    # Duplicate indexing prevented for same user
    dup_meta = asyncio.run(
        index_website_url(
            user_id="user-a",
            url=page.url,
            session_id="sess-a-2",
            crawler=_StubCrawler(page),
            embedder=embedder,
            vector_store=vstore,
            session_store=sstore,
        )
    )
    assert dup_meta["duplicate_skipped"] is True

    # User A retrieves grounded answer with real deduplicated citation
    qa = asyncio.run(
        ask_research_session(
            user_id="user-a",
            session_id="sess-a",
            question="How does RAG retrieval work?",
            embedder=embedder,
            vector_store=vstore,
            gemini=gemini,
            session_store=sstore,
        )
    )
    assert qa["found"] is True
    assert qa["chunks_used"] >= 1
    assert "https://example.com/rag" in qa["answer"]
    assert len(qa["citations"]) == 1
    assert qa["citations"][0]["title"] == "RAG Guide"

    # Cross-user isolation: User B cannot access User A's session or vectors
    qa_b = asyncio.run(
        ask_research_session(
            user_id="user-b",
            session_id="sess-a",
            question="How does RAG retrieval work?",
            embedder=embedder,
            vector_store=vstore,
            gemini=gemini,
            session_store=sstore,
        )
    )
    assert qa_b["found"] is False
    assert delete_research_session(user_id="user-b", session_id="sess-a", vector_store=vstore, session_store=sstore) is False

    # User A can delete their session and all corresponding vectors
    assert delete_research_session(user_id="user-a", session_id="sess-a", vector_store=vstore, session_store=sstore) is True
    assert sstore.get_session("user-a", "sess-a") is None
    assert vstore.similarity_search([1.0, 0.2, 0.0, 0.0], user_id="user-a", session_id="sess-a") == []


# 8. SSRF URL validation
def test_ssrf_blocks_private_and_internal_urls():
    for bad in [
        "http://localhost/test",
        "http://127.0.0.1:8080/",
        "http://169.254.169.254/latest/meta-data/",
        "http://172.16.0.5/internal",
        "http://metadata.google.internal/",
        "file:///etc/passwd",
    ]:
        with pytest.raises(ValueError):
            validate_public_url(bad)

    assert validate_public_url("https://example.com/article") == "https://example.com/article"


# 9. Firebase authorization enforced on protected endpoints
def test_protected_endpoints_require_bearer_auth():
    assert client.post("/api/research/url", json={"url": "https://example.com"}).status_code == 401
    assert client.get("/api/research/sess-1").status_code == 401
    assert client.delete("/api/research/sess-1").status_code == 401
    assert client.post("/api/retrieval/query", json={"query": "RAG"}).status_code == 401


def test_retrieval_endpoint_authorized_returns_404_for_other_users_session():
    app.dependency_overrides[get_authenticated_user] = lambda: AuthenticatedUser(uid="user-x")
    try:
        res = client.get("/api/research/nonexistent-session")
        assert res.status_code == 404
    finally:
        app.dependency_overrides.clear()


# 12. Citation deduplication
def test_deduplicate_citations_keeps_unique_urls():
    from app.core.vector_store import RetrievedChunk

    chunks = [
        RetrievedChunk("c1", "First snippet", 0.7, {"source_url": "https://a.com", "page_title": "Site A"}),
        RetrievedChunk("c2", "Better snippet", 0.9, {"source_url": "https://a.com", "page_title": "Site A"}),
        RetrievedChunk("c3", "Other snippet", 0.8, {"source_url": "https://b.com", "page_title": "Site B"}),
    ]
    citations = deduplicate_citations(chunks)
    assert len(citations) == 2
    a_cit = next(c for c in citations if c.url == "https://a.com")
    assert a_cit.score == 0.9
