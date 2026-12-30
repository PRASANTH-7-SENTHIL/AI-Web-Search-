"""Multi-format document validation & extraction service (PDF, DOCX, TXT, CSV, MD, HTML)."""

import csv
import io
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set

from app.config import settings
from app.core.chunking import clean_extracted_text
from app.services.crawler_service import parse_html_to_page

ALLOWED_EXTENSIONS: Set[str] = {".pdf", ".docx", ".txt", ".csv", ".md", ".markdown", ".html", ".htm"}

ALLOWED_MIME_PREFIXES: Dict[str, Set[str]] = {
    ".pdf": {"application/pdf", "application/octet-stream"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
        "application/octet-stream",
    },
    ".txt": {"text/plain", "application/octet-stream"},
    ".csv": {"text/csv", "application/csv", "text/plain", "application/octet-stream"},
    ".md": {"text/markdown", "text/plain", "application/octet-stream"},
    ".markdown": {"text/markdown", "text/plain", "application/octet-stream"},
    ".html": {"text/html", "application/octet-stream"},
    ".htm": {"text/html", "application/octet-stream"},
}


class DocumentValidationError(ValueError):
    """Raised when an uploaded file fails extension, MIME, signature, or size validation."""


class DocumentExtractionError(RuntimeError):
    """Raised when text cannot be extracted from a document (including scanned PDFs)."""

    def __init__(self, message: str, code: str = "extraction_failed") -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class PageContent:
    page_number: int
    text: str


@dataclass(frozen=True)
class ExtractedDocument:
    filename: str
    file_type: str
    file_size: int
    pages: List[PageContent] = field(default_factory=list)

    @property
    def total_pages(self) -> int:
        return len(self.pages)


def validate_upload_file(filename: str, content_type: str, data: bytes) -> str:
    """Validate extension, MIME type, file signature, and size limit."""
    safe_name = os.path.basename(filename or "").strip()
    if not safe_name:
        raise DocumentValidationError("Uploaded file must have a valid filename.")

    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise DocumentValidationError(
            f"Unsupported file format '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}."
        )

    if len(data) == 0:
        raise DocumentValidationError("Uploaded file is empty.")
    if len(data) > settings.max_upload_bytes:
        raise DocumentValidationError("Uploaded file exceeds the maximum allowed size limit.")

    mime = (content_type or "application/octet-stream").split(";")[0].strip().lower()
    allowed_mimes = ALLOWED_MIME_PREFIXES.get(ext, set())
    if mime and mime not in allowed_mimes:
        raise DocumentValidationError(f"MIME type '{mime}' is not allowed for '{ext}' files.")

    # Basic magic-byte signature verification
    if ext == ".pdf" and not data.startswith(b"%PDF-"):
        raise DocumentValidationError("File signature does not match a valid PDF document.")
    if ext == ".docx" and not data.startswith(b"PK\x03\x04"):
        raise DocumentValidationError("File signature does not match a valid DOCX archive.")

    return ext


def _decode_bytes(data: bytes) -> str:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("latin-1", errors="replace")


def _extract_pdf(file_path: str) -> List[PageContent]:
    """Extract per-page text from PDF using PyMuPDF (fitz)."""
    try:
        import fitz  # type: ignore
    except ImportError as exc:
        raise DocumentExtractionError(
            "PyMuPDF (pymupdf) is not installed on the server. Install it to parse PDF files.",
            code="dependency_missing",
        ) from exc

    pages: List[PageContent] = []
    with fitz.open(file_path) as doc:
        for idx, page in enumerate(doc, start=1):
            text = clean_extracted_text(page.get_text("text") or "")
            if text:
                pages.append(PageContent(page_number=idx, text=text))

    if not pages:
        raise DocumentExtractionError(
            "No extractable text found in this PDF. It may be a scanned document requiring OCR processing.",
            code="ocr_required",
        )
    return pages


def _extract_docx(file_path: str) -> List[PageContent]:
    """Extract structured paragraphs and headings from DOCX using python-docx."""
    try:
        from docx import Document  # type: ignore
    except ImportError as exc:
        raise DocumentExtractionError(
            "python-docx is not installed on the server. Install it to parse DOCX files.",
            code="dependency_missing",
        ) from exc

    doc = Document(file_path)
    lines: List[str] = []
    for para in doc.paragraphs:
        txt = (para.text or "").strip()
        if not txt:
            continue
        style_name = (para.style.name or "").lower() if para.style else ""
        if "heading" in style_name:
            lines.append(f"## {txt}")
        else:
            lines.append(txt)

    cleaned = clean_extracted_text("\n\n".join(lines))
    if not cleaned:
        raise DocumentExtractionError("DOCX document contains no readable text.")
    return [PageContent(page_number=1, text=cleaned)]


def _extract_csv(data: bytes) -> List[PageContent]:
    """Convert CSV rows into clean readable key-value text lines."""
    raw = _decode_bytes(data)
    reader = csv.reader(io.StringIO(raw))
    rows = [r for r in reader if any(cell.strip() for cell in r)]
    if not rows:
        raise DocumentExtractionError("CSV file contains no readable rows.")

    header = [h.strip() for h in rows[0]]
    lines: List[str] = [f"# CSV Data ({len(rows) - 1} rows)"]
    for row_idx, row in enumerate(rows[1:], start=1):
        pairs = [
            f"{header[i] if i < len(header) else f'col_{i+1}'}: {cell.strip()}"
            for i, cell in enumerate(row)
            if cell.strip()
        ]
        if pairs:
            lines.append(f"Row {row_idx}: " + " | ".join(pairs))

    cleaned = clean_extracted_text("\n".join(lines))
    if not cleaned:
        raise DocumentExtractionError("CSV file contains no extractable content.")
    return [PageContent(page_number=1, text=cleaned)]


def _extract_txt_or_markdown(data: bytes) -> List[PageContent]:
    cleaned = clean_extracted_text(_decode_bytes(data))
    if not cleaned:
        raise DocumentExtractionError("Document contains no readable text.")
    return [PageContent(page_number=1, text=cleaned)]


def _extract_html(data: bytes, filename: str) -> List[PageContent]:
    html = _decode_bytes(data)
    page = parse_html_to_page(html, url=f"file://{filename}", extractor="html_bs4")
    if not page.content:
        raise DocumentExtractionError("HTML document contains no readable text.")
    return [PageContent(page_number=1, text=page.content)]


def extract_document_bytes(filename: str, content_type: str, data: bytes) -> ExtractedDocument:
    """Validate and securely extract document text using automatic temp-file cleanup."""
    ext = validate_upload_file(filename, content_type, data)
    safe_name = os.path.basename(filename)
    file_type = ext.lstrip(".").upper()
    if file_type == "MARKDOWN":
        file_type = "MD"
    if file_type == "HTM":
        file_type = "HTML"

    if ext in {".txt", ".md", ".markdown"}:
        pages = _extract_txt_or_markdown(data)
    elif ext == ".csv":
        pages = _extract_csv(data)
    elif ext in {".html", ".htm"}:
        pages = _extract_html(data, safe_name)
    else:
        tmp_path: Optional[str] = None
        try:
            with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
                tmp.write(data)
                tmp_path = tmp.name
            pages = _extract_pdf(tmp_path) if ext == ".pdf" else _extract_docx(tmp_path)
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    return ExtractedDocument(
        filename=safe_name,
        file_type=file_type,
        file_size=len(data),
        pages=pages,
    )
