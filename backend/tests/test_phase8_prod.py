"""Phase 8 production readiness tests: security headers, retry helper, deploy manifests & secret scan."""

import asyncio
import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.retry import retry_async  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app)


def test_security_headers_present():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.headers.get("X-Content-Type-Options") == "nosniff"
    assert response.headers.get("X-Frame-Options") == "DENY"
    assert response.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"


def test_retry_async_recovers_from_transient_error():
    attempts = {"count": 0}

    async def _flaky():
        attempts["count"] += 1
        if attempts["count"] < 2:
            raise RuntimeError("transient glitch")
        return "ok"

    result = asyncio.run(retry_async(_flaky, retries=2, base_delay_seconds=0.01))
    assert result == "ok"
    assert attempts["count"] == 2


def test_deployment_manifests_valid_and_secret_free():
    render_yaml = (ROOT_DIR / "render.yaml").read_text(encoding="utf-8")
    assert "healthCheckPath: /api/health" in render_yaml
    assert "mountPath: /var/data/chroma" in render_yaml
    assert "tvly-" not in render_yaml
    assert "AQ.Ab8" not in render_yaml

    vercel_cfg = json.loads((ROOT_DIR / "vercel.json").read_text(encoding="utf-8"))
    assert vercel_cfg["cleanUrls"] is True
    assert any(h["key"] == "X-Content-Type-Options" for h in vercel_cfg["headers"][0]["headers"])

    fb_cfg = json.loads((ROOT_DIR / "firebase.json").read_text(encoding="utf-8"))
    assert fb_cfg["firestore"]["rules"] == "firestore.rules"
    assert fb_cfg["storage"]["rules"] == "storage.rules"


def test_no_backend_secrets_leaked_in_tracked_source():
    patterns = ["tvly-42bB", "AQ.Ab8RN6"]
    checked = [
        ROOT_DIR / "index.html",
        ROOT_DIR / "login.html",
        ROOT_DIR / "app.html",
        ROOT_DIR / "app.js",
        ROOT_DIR / "api-client.js",
        ROOT_DIR / "landing.js",
        ROOT_DIR / "login.js",
        ROOT_DIR / "firebase-config.example.js",
        ROOT_DIR / ".env.example",
        BACKEND_DIR / ".env.example",
    ]
    for path in checked:
        text = path.read_text(encoding="utf-8")
        for pat in patterns:
            assert pat not in text, f"Secret leaked in {path}"
