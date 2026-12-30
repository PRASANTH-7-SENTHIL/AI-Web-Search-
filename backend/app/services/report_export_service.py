"""Research report export service supporting Markdown (built-in) and optional DOCX/PDF."""

import io
from datetime import datetime, timezone
from typing import List, Optional


class ExportDependencyError(RuntimeError):
    """Raised when an optional export format dependency (DOCX/PDF) is not installed."""


def build_markdown_report(
    *,
    title: str,
    executive_summary: str,
    report_body: str,
    sources: List[dict],
    generated_at: Optional[str] = None,
) -> str:
    """Format a clean, readable Markdown research report with clickable source citations."""
    timestamp = generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        f"# {title}",
        "",
        f"*Generated: {timestamp}*",
        "",
        "## Executive Summary",
        executive_summary.strip() or "Summary generated from verified web and document sources.",
        "",
        "## Research Findings & Analysis",
        report_body.strip(),
        "",
        "## Source References",
    ]
    if sources:
        for idx, src in enumerate(sources, start=1):
            src_title = src.get("title") or src.get("url") or f"Source {idx}"
            src_url = src.get("url") or ""
            domain = src.get("domain") or ""
            meta = f" ({domain})" if domain else ""
            if src_url:
                lines.append(f"{idx}. [{src_title}]({src_url}){meta}")
            else:
                lines.append(f"{idx}. {src_title}{meta}")
    else:
        lines.append("No external sources recorded.")
    lines.append("")
    return "\n".join(lines)


def export_docx_bytes(markdown_text: str, title: str) -> bytes:
    """Export report to DOCX bytes when python-docx is installed."""
    try:
        from docx import Document  # type: ignore
    except ImportError as exc:
        raise ExportDependencyError(
            "python-docx is not installed. Run `pip install python-docx` to enable DOCX export."
        ) from exc

    doc = Document()
    doc.add_heading(title, level=0)
    for line in markdown_text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("### "):
            doc.add_heading(stripped[4:], level=3)
        elif stripped.startswith("## "):
            doc.add_heading(stripped[3:], level=2)
        elif stripped.startswith("# "):
            continue
        elif stripped.startswith(("- ", "* ")):
            doc.add_paragraph(stripped[2:], style="List Bullet")
        else:
            doc.add_paragraph(stripped)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def export_pdf_bytes(markdown_text: str, title: str) -> bytes:
    """Export report to PDF bytes when PyMuPDF (fitz) is installed."""
    try:
        import fitz  # type: ignore
    except ImportError as exc:
        raise ExportDependencyError(
            "PyMuPDF (pymupdf) is not installed. Run `pip install pymupdf` to enable PDF export."
        ) from exc

    doc = fitz.open()
    page = doc.new_page()
    margin = 50
    y = margin
    page.insert_text((margin, y), title[:80], fontsize=16)
    y += 28

    for raw in markdown_text.splitlines():
        line = raw.strip()
        if not line:
            y += 8
            continue
        if y > page.rect.height - margin:
            page = doc.new_page()
            y = margin
        page.insert_text((margin, y), line[:105], fontsize=10)
        y += 14

    return doc.tobytes()
