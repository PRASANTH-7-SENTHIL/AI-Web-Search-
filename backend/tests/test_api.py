"""Phase 2 API & security tests for the AI Web Search & Retrieval backend."""

import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402
from app.schemas.search_schema import SourceResult  # noqa: E402
from app.services.tavily_service import TavilyService  # noqa: E402
from app.services.gemini_service import ServiceConfigurationError  # noqa: E402

client = TestClient(app)


def test_root_startup():
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["health"] == "/api/health"


def test_health_endpoint():
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "integrations" in data


def test_invalid_search_request():
    response = client.post("/api/search", json={"query": "   "})
    assert response.status_code == 422
    assert response.json()["error"] == "validation_error"


def test_missing_tavily_api_key_handling(monkeypatch):
    async def _raise_missing(self, query, max_results=5, search_depth=None):
        raise ServiceConfigurationError("Tavily API key is not configured on the server.")

    monkeypatch.setattr(TavilyService, "search", _raise_missing)
    response = client.post("/api/search", json={"query": "FastAPI docs"})
    assert response.status_code == 503
    assert response.json()["error"] == "service_not_configured"


def test_search_endpoint_returns_structured_results(monkeypatch):
    from app.services.gemini_service import GeminiService

    async def _fake_search(self, query, max_results=5, search_depth=None):
        return [
            SourceResult(
                title="FastAPI Documentation",
                url="https://fastapi.tiangolo.com/",
                content="FastAPI is a modern web framework for building APIs with Python.",
                score=0.98,
            )
        ]

    async def _fake_grounded(self, query, sources, history=None):
        return "FastAPI is a modern Python web framework [1]."

    monkeypatch.setattr(TavilyService, "search", _fake_search)
    monkeypatch.setattr(GeminiService, "generate_grounded_answer", _fake_grounded)
    response = client.post("/api/search", json={"query": "FastAPI", "max_results": 3, "search_depth": "basic"})
    assert response.status_code == 200
    body = response.json()
    assert body["total_results"] == 1
    assert body["results"][0]["title"] == "FastAPI Documentation"
    assert body["results"][0]["url"] == "https://fastapi.tiangolo.com/"
    assert "[1]" in body["answer"]


def test_url_validator_blocks_internal_targets():
    from app.database.firebase import AuthenticatedUser, get_authenticated_user

    app.dependency_overrides[get_authenticated_user] = lambda: AuthenticatedUser(uid="user-test")
    try:
        for bad_url in [
            "http://localhost:8000/secret",
            "http://127.0.0.1/admin",
            "http://192.168.1.10/config",
            "http://10.0.0.1/internal",
            "ftp://example.com/file.txt",
        ]:
            response = client.post("/api/research/url", json={"url": bad_url})
            assert response.status_code == 422, f"Expected 422 for {bad_url}, got {response.status_code}"
    finally:
        app.dependency_overrides.clear()


def test_pending_endpoints_validate_and_do_not_fake_ai():
    # Protected endpoints reject unauthenticated requests with 401
    url_res = client.post("/api/research/url", json={"url": "https://example.com/article"})
    assert url_res.status_code == 401

    ask_res = client.post("/api/research/ask", json={"session_id": "sess-1", "question": "Summarize this page"})
    assert ask_res.status_code == 401


def test_request_size_limit():
    response = client.post(
        "/api/search",
        content="{}",
        headers={"content-type": "application/json", "content-length": "5000000"},
    )
    assert response.status_code == 413
