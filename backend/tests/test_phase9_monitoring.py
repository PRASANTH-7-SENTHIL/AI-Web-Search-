"""Phase 9 tests: Monitoring, Request-ID, Admin RBAC, User Feedback isolation & CI workflow."""

import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import settings  # noqa: E402
from app.database.firebase import AuthenticatedUser, get_authenticated_user  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app)


def test_request_id_header_and_detailed_health():
    res = client.get("/api/health/detailed")
    assert res.status_code == 200
    assert res.headers.get("X-Request-ID")
    data = res.json()
    assert data["status"] == "ok"
    assert "uptime_seconds" in data
    assert "components" in data


def test_admin_endpoints_enforce_rbac(monkeypatch):
    # Unauthenticated -> 401
    assert client.get("/api/admin/analytics").status_code == 401
    assert client.get("/api/admin/errors").status_code == 401
    assert client.get("/api/admin/feedback").status_code == 401

    # Normal authenticated user (NOT in ADMIN_UIDS) -> 403
    monkeypatch.setattr(settings, "admin_uids", "admin-uid-999")
    app.dependency_overrides[get_authenticated_user] = lambda: AuthenticatedUser(uid="regular-user-1")
    try:
        assert client.get("/api/admin/analytics").status_code == 403
        assert client.get("/api/admin/errors").status_code == 403
        assert client.get("/api/admin/feedback").status_code == 403

        # Explicit admin UID -> 200 with real telemetry
        app.dependency_overrides[get_authenticated_user] = lambda: AuthenticatedUser(uid="admin-uid-999")
        analytics = client.get("/api/admin/analytics")
        assert analytics.status_code == 200
        body = analytics.json()
        assert "totals" in body
        assert "telemetry" in body
        assert body["telemetry"]["total_requests"] >= 1
    finally:
        app.dependency_overrides.clear()


def test_user_feedback_submission_isolation_and_admin_review(monkeypatch):
    monkeypatch.setattr(settings, "admin_uids", "admin-fb")

    # User A submits feedback
    app.dependency_overrides[get_authenticated_user] = lambda: AuthenticatedUser(uid="fb-user-a")
    try:
        created = client.post(
            "/api/feedback",
            json={"type": "rating", "rating": 5, "description": "Very accurate citations!", "relatedId": "chat-1"},
        )
        assert created.status_code == 201
        fb_id = created.json()["feedbackId"]

        # User B cannot see User A's feedback
        app.dependency_overrides[get_authenticated_user] = lambda: AuthenticatedUser(uid="fb-user-b")
        b_list = client.get("/api/feedback/me").json()["feedback"]
        assert all(item["feedbackId"] != fb_id for item in b_list)

        # Admin can list and resolve feedback
        app.dependency_overrides[get_authenticated_user] = lambda: AuthenticatedUser(uid="admin-fb")
        all_fb = client.get("/api/admin/feedback").json()["feedback"]
        assert any(item["feedbackId"] == fb_id for item in all_fb)

        updated = client.patch(f"/api/admin/feedback/{fb_id}", json={"status": "resolved"})
        assert updated.status_code == 200
        assert updated.json()["status"] == "resolved"
    finally:
        app.dependency_overrides.clear()


def test_github_actions_ci_workflow_exists():
    ci_path = ROOT_DIR / ".github" / "workflows" / "ci.yml"
    assert ci_path.exists()
    content = ci_path.read_text(encoding="utf-8")
    assert "pytest backend/tests" in content
    assert "node --check" in content
