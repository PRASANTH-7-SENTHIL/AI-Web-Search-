"""Multi-step AI Research Agent & Report Export endpoints."""

from typing import List, Literal

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, Field

from app.pipelines.research_agent_pipeline import run_research_agent
from app.services.report_export_service import (
    ExportDependencyError,
    build_markdown_report,
    export_docx_bytes,
    export_pdf_bytes,
)

router = APIRouter(prefix="/agent")


class AgentResearchRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=2000)
    max_sub_queries: int = Field(default=3, ge=1, le=4)
    max_results_per_query: int = Field(default=4, ge=1, le=6)


class ReportExportRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    executive_summary: str = Field(default="", max_length=4000)
    report_body: str = Field(..., min_length=1, max_length=50000)
    sources: List[dict] = Field(default_factory=list)
    format: Literal["markdown", "docx", "pdf"] = "markdown"


@router.post("/research", summary="Run bounded multi-step AI research agent")
async def agent_research(request: AgentResearchRequest):
    return await run_research_agent(
        question=request.question.strip(),
        max_sub_queries=request.max_sub_queries,
        max_results_per_query=request.max_results_per_query,
    )


@router.post("/export", summary="Export a research report as Markdown, DOCX, or PDF")
async def export_report(request: ReportExportRequest):
    markdown = build_markdown_report(
        title=request.title,
        executive_summary=request.executive_summary,
        report_body=request.report_body,
        sources=request.sources,
    )

    safe_slug = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in request.title)[:48] or "report"

    if request.format == "markdown":
        return Response(
            content=markdown.encode("utf-8"),
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{safe_slug}.md"'},
        )

    try:
        if request.format == "docx":
            data = export_docx_bytes(markdown, request.title)
            return Response(
                content=data,
                media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                headers={"Content-Disposition": f'attachment; filename="{safe_slug}.docx"'},
            )
        data = export_pdf_bytes(markdown, request.title)
        return Response(
            content=data,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{safe_slug}.pdf"'},
        )
    except ExportDependencyError as exc:
        raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail=str(exc)) from exc
