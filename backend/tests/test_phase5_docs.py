"""Phase 5 automated tests: URL history, multi-format extraction, Library, page citations & vector cleanup."""

import asyncio
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.vector_store import InMemoryVectorStore  # noqa: E402
from app.database.firebase import (  # noqa: E402
    AuthenticatedUser,
    LibraryMetadataStore,
    get_authenticated_user,
    get_library_store,
)
from app.main import app  # noqa: E402
from app.pipelines.document_pipeline import (  # noqa: E402
    ask_document,
    delete_document_and_vectors,
    delete_library_file_and_vectors,
    ingest_document,
)
from app.services.document_service import (  # noqa: E402
    DocumentExtractionError,
    DocumentValidationError,
    extract_document_bytes,
    validate_upload_file,
)
from app.services.embedding_service import EmbeddingService  # noqa: E402
from app.services.gemini_service import GeminiService  # noqa: E402

client = TestClient(app)


class _StubEmbedder(EmbeddingService):
    def __init__(self):
        super().__init__(api_key="unit-test", model="test-embed")

    async def _embed_batch(self, texts, task_type):
        return [[1.0, 0.1, 0.0, 0.0] for _ in texts]


class _StubGemini(GeminiService):
    def __init__(self):
        super().__init__(api_key="unit-test", model="test-gemini")

    async def generate_grounded_answer(self, query, sources, history=None):
        return f"Document answer citing [1] ({sources[0].url})."


def test_txt_and_markdown_extraction():
    txt_doc = extract_document_bytes("notes.txt", "text/plain", b"Hello AI web search notes.")
    assert txt_doc.file_type == "TXT"
    assert txt_doc.total_pages == 1
    assert "Hello AI web search" in txt_doc.pages[0].text

    md_doc = extract_document_bytes("guide.md", "text/markdown", b"# Title\n\nSome markdown content.")
    assert md_doc.file_type == "MD"
    assert "# Title" in md_doc.pages[0].text


def test_csv_extraction():
    csv_bytes = b"Name,Role\nAlice,Researcher\nBob,Engineer\n"
    doc = extract_document_bytes("team.csv", "text/csv", csv_bytes)
    assert doc.file_type == "CSV"
    assert "Alice" in doc.pages[0].text
    assert "Engineer" in doc.pages[0].text


def test_html_extraction():
    html_bytes = b"<html><head><title>Doc</title></head><body><nav>Menu</nav><main><h1>Topic</h1><p>Useful facts.</p></main></body></html>"
    doc = extract_document_bytes("page.html", "text/html", html_bytes)
    assert doc.file_type == "HTML"
    assert "Useful facts." in doc.pages[0].text
    assert "Menu" not in doc.pages[0].text


def test_file_validation_blocks_bad_extension_and_fake_pdf_signature():
    with pytest.raises(DocumentValidationError):
        validate_upload_file("malware.exe", "application/octet-stream", b"MZ123")

    with pytest.raises(DocumentValidationError):
        validate_upload_file("fake.pdf", "application/pdf", b"not actually a pdf")

    with pytest.raises(DocumentValidationError):
        validate_upload_file("empty.txt", "text/plain", b"")

    assert validate_upload_file("valid.pdf", "application/pdf", b"%PDF-1.7 sample") == ".pdf"


def test_pdf_and_docx_extraction_hooks(monkeypatch):
    from app.services import document_service

    monkeypatch.setattr(
        document_service,
        "_extract_pdf",
        lambda path: [
            document_service.PageContent(page_number=1, text="Page one RAG overview."),
            document_service.PageContent(page_number=2, text="Page two vector search details."),
        ],
    )
    pdf_doc = extract_document_bytes("paper.pdf", "application/pdf", b"%PDF-1.7 fakebytes")
    assert pdf_doc.file_type == "PDF"
    assert pdf_doc.total_pages == 2
    assert pdf_doc.pages[1].page_number == 2

    monkeypatch.setattr(
        document_service,
        "_extract_docx",
        lambda path: [document_service.PageContent(page_number=1, text="## Summary\n\nDOCX extracted text.")],
    )
    docx_doc = extract_document_bytes("report.docx", "application/zip", b"PK\x03\x04fakezip")
    assert docx_doc.file_type == "DOCX"
    assert "DOCX extracted text." in docx_doc.pages[0].text


def test_document_ingest_page_citations_isolation_and_cleanup():
    vstore = InMemoryVectorStore()
    lstore = LibraryMetadataStore()
    embedder = _StubEmbedder()
    gemini = _StubGemini()

    record = asyncio.run(
        ingest_document(
            user_id="user-1",
            filename="research.txt",
            content_type="text/plain",
            data=b"# Findings\n\nChromaDB stores semantic embeddings for retrieval-augmented generation.",
            embedder=embedder,
            vector_store=vstore,
            library_store=lstore,
        )
    )
    assert record["processingStatus"] == "indexed"
    assert record["chunkCount"] >= 1
    assert record["duplicate_skipped"] is False
    assert record["storagePath"].startswith("user-uploads/user-1/")

    # Duplicate upload skipped cleanly
    dup = asyncio.run(
        ingest_document(
            user_id="user-1",
            filename="research.txt",
            content_type="text/plain",
            data=b"# Findings\n\nChromaDB stores semantic embeddings for retrieval-augmented generation.",
            embedder=embedder,
            vector_store=vstore,
            library_store=lstore,
        )
    )
    assert dup["duplicate_skipped"] is True

    # User 1 gets grounded answer with page-level citation URL (#page=1)
    qa = asyncio.run(
        ask_document(
            user_id="user-1",
            document_id=record["documentId"],
            question="Where are embeddings stored?",
            embedder=embedder,
            vector_store=vstore,
            gemini=gemini,
            library_store=lstore,
        )
    )
    assert qa["found"] is True
    assert "#page=1" in qa["citations"][0]["url"]

    # User 2 cannot access or delete User 1's document
    qa_other = asyncio.run(
        ask_document(
            user_id="user-2",
            document_id=record["documentId"],
            question="Where are embeddings stored?",
            embedder=embedder,
            vector_store=vstore,
            gemini=gemini,
            library_store=lstore,
        )
    )
    assert qa_other["found"] is False
    assert delete_document_and_vectors(user_id="user-2", document_id=record["documentId"], vector_store=vstore, library_store=lstore) is False

    # User 1 deletes via Library → both metadata and vectors removed
    assert delete_library_file_and_vectors(user_id="user-1", file_id=record["fileId"], vector_store=vstore, library_store=lstore) is True
    assert lstore.get_file("user-1", record["fileId"]) is None
    assert vstore.document_exists("user-1", record["documentId"]) is False


def test_failed_extraction_records_status_without_losing_metadata(monkeypatch):
    vstore = InMemoryVectorStore()
    lstore = LibraryMetadataStore()
    embedder = _StubEmbedder()

    with pytest.raises(DocumentExtractionError) as exc_info:
        asyncio.run(
            ingest_document(
                user_id="user-1",
                filename="blank.txt",
                content_type="text/plain",
                data=b"   \n\t  ",
                embedder=embedder,
                vector_store=vstore,
                library_store=lstore,
            )
        )
    assert "fileId=" in str(exc_info.value)
    files = lstore.list_files("user-1")
    assert len(files) == 1
    assert files[0]["processingStatus"] == "failed"
    assert files[0]["processingError"]


def test_api_routes_auth_and_research_history():
    # Unauthenticated calls rejected
    assert client.get("/api/research/history").status_code == 401
    assert client.get("/api/documents").status_code == 401
    assert client.get("/api/library").status_code == 401

    # Authenticated user receives isolated lists
    app.dependency_overrides[get_authenticated_user] = lambda: AuthenticatedUser(uid="user-auth-1")
    try:
        hist = client.get("/api/research/history")
        assert hist.status_code == 200
        assert "sessions" in hist.json()

        docs = client.get("/api/documents")
        assert docs.status_code == 200
        assert "documents" in docs.json()

        lib = client.get("/api/library")
        assert lib.status_code == 200
        assert "files" in lib.json()
    finally:
        app.dependency_overrides.clear()
