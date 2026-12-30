"""Phase 6 automated tests: Profile, Persistent Chats, Isolation, Auth, and Firebase Security Rules."""

import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database.firebase import (  # noqa: E402
    AuthenticatedUser,
    UserProfileStore,
    get_authenticated_user,
)
from app.main import app  # noqa: E402

client = TestClient(app)


def test_profile_and_chat_endpoints_require_auth():
    assert client.get("/api/profile").status_code == 401
    assert client.patch("/api/profile", json={"fullName": "Alice"}).status_code == 401
    assert client.delete("/api/profile/avatar").status_code == 401
    assert client.get("/api/chats").status_code == 401
    assert client.post("/api/chats", json={"title": "Test"}).status_code == 401


def test_profile_creation_edit_google_non_overwrite_and_avatar_removal():
    store = UserProfileStore()
    profile = store.get_or_create_on_login(
        uid="uid-1",
        email="alice@example.com",
        display_name="Alice Google",
        photo_url="https://lh3.googleusercontent.com/photo.jpg",
        auth_provider="google",
    )
    assert profile["fullName"] == "Alice Google"
    assert profile["profileImageUrl"].startswith("https://")

    # User edits profile
    store.update_profile("uid-1", {"fullName": "Alice Researcher", "phoneNumber": "+15551234567"})

    # Repeat Google login must NOT overwrite user-edited fields
    after_login = store.get_or_create_on_login(
        uid="uid-1",
        email="alice@example.com",
        display_name="Alice Google",
        photo_url="https://lh3.googleusercontent.com/new.jpg",
        auth_provider="google",
    )
    assert after_login["fullName"] == "Alice Researcher"
    assert after_login["phoneNumber"] == "+15551234567"
    assert after_login["profileImageUrl"] == "https://lh3.googleusercontent.com/photo.jpg"

    # Remove avatar
    removed = store.remove_avatar("uid-1")
    assert removed["profileImageUrl"] == ""


def test_profile_and_persistent_chat_full_lifecycle_and_isolation():
    # Authenticate as User A
    app.dependency_overrides[get_authenticated_user] = lambda: AuthenticatedUser(
        uid="user-a-p6", email="a@example.com", name="User A"
    )
    try:
        prof = client.get("/api/profile")
        assert prof.status_code == 200
        assert prof.json()["uid"] == "user-a-p6"

        updated = client.patch("/api/profile", json={"fullName": "Dr. A", "phoneNumber": "1234567890"})
        assert updated.status_code == 200
        assert updated.json()["fullName"] == "Dr. A"

        # Create chat & append messages (auto-title from first user message)
        created = client.post("/api/chats", json={"title": "New Chat", "searchMode": "web_search"})
        assert created.status_code == 201
        chat_id = created.json()["chatId"]

        m1 = client.post(
            f"/api/chats/{chat_id}/messages",
            json={"role": "user", "content": "Explain hybrid vector search architectures"},
        )
        assert m1.status_code == 201

        m2 = client.post(
            f"/api/chats/{chat_id}/messages",
            json={
                "role": "assistant",
                "content": "Hybrid search combines BM25 and dense vectors.",
                "sources": [{"title": "Guide", "url": "https://example.com"}],
                "status": "completed",
            },
        )
        assert m2.status_code == 201

        # Reopen chat
        reopened = client.get(f"/api/chats/{chat_id}")
        assert reopened.status_code == 200
        assert "Explain hybrid vector search" in reopened.json()["title"]
        assert len(reopened.json()["messages"]) == 2

        # Pin & rename chat
        patched = client.patch(f"/api/chats/{chat_id}", json={"title": "Hybrid Search Deep Dive", "isPinned": True})
        assert patched.status_code == 200
        assert patched.json()["title"] == "Hybrid Search Deep Dive"
        assert patched.json()["isPinned"] is True

        # Search chats
        search_res = client.get("/api/chats?search=Deep%20Dive")
        assert search_res.status_code == 200
        assert any(c["chatId"] == chat_id for c in search_res.json()["chats"])

        # Switch to User B: cross-user access must return 404
        app.dependency_overrides[get_authenticated_user] = lambda: AuthenticatedUser(
            uid="user-b-p6", email="b@example.com", name="User B"
        )
        assert client.get(f"/api/chats/{chat_id}").status_code == 404
        assert client.patch(f"/api/chats/{chat_id}", json={"title": "Hacked"}).status_code == 404
        assert client.delete(f"/api/chats/{chat_id}").status_code == 404
        assert client.get("/api/chats").json()["chats"] == []

        # Switch back to User A and delete chat
        app.dependency_overrides[get_authenticated_user] = lambda: AuthenticatedUser(
            uid="user-a-p6", email="a@example.com", name="User A"
        )
        del_res = client.delete(f"/api/chats/{chat_id}")
        assert del_res.status_code == 200
        assert client.get(f"/api/chats/{chat_id}").status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_firebase_security_rules_exist_and_deny_public_access():
    fs_rules = (ROOT_DIR / "firestore.rules").read_text(encoding="utf-8")
    assert "rules_version = '2'" in fs_rules
    assert "allow read, write: if false;" in fs_rules
    assert "isOwner(userId)" in fs_rules
    assert "allow read, write: if true;" not in fs_rules

    st_rules = (ROOT_DIR / "storage.rules").read_text(encoding="utf-8")
    assert "rules_version = '2'" in st_rules
    assert "profile-images/{userId}" in st_rules
    assert "user-uploads/{userId}/{fileId}" in st_rules
    assert "allow read, write: if false;" in st_rules
    assert "allow read, write: if true;" not in st_rules
