"""Application entry point for the AI Web Search & Retrieval FastAPI backend."""

import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

_FRONTEND_ROOT = Path(__file__).resolve().parents[2]
_ALLOWED_STATIC_EXTS = {".html", ".css", ".js", ".svg", ".png", ".jpg", ".jpeg", ".webp", ".ico", ".json"}

from app.api.router import api_router
from app.config import settings
from app.core.logging import configure_logging, get_logger
from app.services.gemini_service import (
    ExternalServiceError,
    RateLimitError,
    ServiceConfigurationError,
)

configure_logging(settings.log_level)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting %s v%s (%s)", settings.app_name, settings.app_version, settings.app_env)
    yield
    logger.info("Shutting down %s", settings.app_name)


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Backend API for AI Web Search, URL Research, and Document Retrieval.",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# CORS configured via FRONTEND_URL / ALLOWED_ORIGINS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


_rate_buckets: dict[str, deque[float]] = defaultdict(deque)


@app.middleware("http")
async def security_and_rate_limit_middleware(request: Request, call_next):
    # Basic per-IP sliding-window rate limit (exempt health check)
    if request.url.path != f"{settings.api_prefix}/health":
        client_ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        bucket = _rate_buckets[client_ip]
        while bucket and now - bucket[0] > 60.0:
            bucket.popleft()
        if len(bucket) >= settings.rate_limit_requests_per_minute:
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"error": "rate_limit_exceeded", "detail": "Too many requests. Please slow down."},
            )
        bucket.append(now)

    start_time = time.perf_counter()
    request_id = request.headers.get("X-Request-ID") or f"req_{uuid.uuid4().hex[:12]}"
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start_time) * 1000.0

    from app.core.monitoring import get_monitor
    get_monitor().record_request(
        path=request.url.path,
        status_code=response.status_code,
        latency_ms=elapsed_ms,
        request_id=request_id,
    )

    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.middleware("http")
async def limit_request_size(request: Request, call_next):
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > settings.max_request_bytes:
                return JSONResponse(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    content={"detail": "Request payload exceeds the maximum allowed size."},
                )
        except ValueError:
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"detail": "Invalid Content-Length header."},
            )
    return await call_next(request)


# Centralized exception handlers (never leak stack traces or secrets)
@app.exception_handler(ServiceConfigurationError)
async def handle_config_error(request: Request, exc: ServiceConfigurationError):
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"error": "service_not_configured", "detail": str(exc)},
    )


@app.exception_handler(RateLimitError)
async def handle_rate_limit_error(request: Request, exc: RateLimitError):
    return JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        content={"error": "rate_limit_exceeded", "detail": str(exc)},
    )


@app.exception_handler(ExternalServiceError)
async def handle_external_error(request: Request, exc: ExternalServiceError):
    return JSONResponse(
        status_code=status.HTTP_502_BAD_GATEWAY,
        content={"error": "upstream_service_error", "detail": str(exc)},
    )


@app.exception_handler(RequestValidationError)
async def handle_validation_error(request: Request, exc: RequestValidationError):
    errors = [
        {"field": ".".join(str(p) for p in err.get("loc", [])), "message": err.get("msg", "Invalid value")}
        for err in exc.errors()
    ]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"error": "validation_error", "details": errors},
    )


@app.exception_handler(Exception)
async def handle_unexpected_error(request: Request, exc: Exception):
    logger.error("Unhandled exception on %s: %s", request.url.path, type(exc).__name__)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"error": "internal_server_error", "detail": "An unexpected error occurred."},
    )


app.include_router(api_router, prefix=settings.api_prefix)


def _serve_frontend_file(filename: str):
    target = (_FRONTEND_ROOT / filename).resolve()
    if not str(target).startswith(str(_FRONTEND_ROOT.resolve())):
        raise HTTPException(status_code=404, detail="Not found")
    if target.is_file() and target.suffix.lower() in _ALLOWED_STATIC_EXTS:
        return FileResponse(target)
    raise HTTPException(status_code=404, detail="Not found")


@app.get("/", include_in_schema=False)
async def root():
    index_path = _FRONTEND_ROOT / "index.html"
    if index_path.is_file():
        return FileResponse(index_path)
    return {
        "service": settings.app_name,
        "version": settings.app_version,
        "health": f"{settings.api_prefix}/health",
        "docs": "/docs",
    }


@app.get("/login", include_in_schema=False)
async def login_page():
    return _serve_frontend_file("login.html")


@app.get("/app", include_in_schema=False)
async def workspace_page():
    return _serve_frontend_file("app.html")


@app.get("/{filename}", include_in_schema=False)
async def static_asset(filename: str):
    # Protect backend/env/source files — serve ONLY safe root frontend assets
    if filename.startswith(".") or filename in {"vercel.json", "firebase.json", "render.yaml", "requirements.txt"}:
        raise HTTPException(status_code=404, detail="Not found")
    return _serve_frontend_file(filename)
