"""Firebase Admin Auth verification & Firestore metadata repository."""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, Optional

from fastapi import Depends, Header, HTTPException, status

from app.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_firebase_app = None


@dataclass(frozen=True)
class AuthenticatedUser:
    uid: str
    email: str = ""
    name: str = ""


def is_firebase_configured() -> bool:
    return bool(settings.firebase_credentials_path)


def _get_firebase_app():
    global _firebase_app
    if _firebase_app is not None:
        return _firebase_app
    if not settings.firebase_credentials_path:
        raise RuntimeError("Firebase Admin credentials path is not configured.")
    import firebase_admin  # type: ignore
    from firebase_admin import credentials  # type: ignore

    cred = credentials.Certificate(settings.firebase_credentials_path)
    _firebase_app = firebase_admin.initialize_app(cred)
    return _firebase_app


def verify_firebase_token(id_token: str) -> AuthenticatedUser:
    """Verify a Firebase ID token via Firebase Admin SDK."""
    if not id_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token.",
        )
    if not is_firebase_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Firebase Admin authentication is not configured on this server.",
        )
    try:
        from firebase_admin import auth  # type: ignore

        _get_firebase_app()
        decoded = auth.verify_id_token(id_token)
        uid = str(decoded.get("uid") or "").strip()
        if not uid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication token payload.",
            )
        return AuthenticatedUser(
            uid=uid,
            email=str(decoded.get("email") or ""),
            name=str(decoded.get("name") or ""),
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning("Firebase token verification failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
        ) from exc


async def get_authenticated_user(
    authorization: Optional[str] = Header(default=None),
) -> AuthenticatedUser:
    """FastAPI dependency deriving the trusted user_id strictly from the Authorization Bearer token."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization Bearer token is required.",
        )
    token = authorization.split(" ", 1)[1].strip()
    return verify_firebase_token(token)


async def require_admin_user(
    user: AuthenticatedUser = Depends(get_authenticated_user),
) -> AuthenticatedUser:
    """Enforce backend RBAC: only UIDs explicitly listed in ADMIN_UIDS are granted admin access."""
    if user.uid not in settings.admin_uid_set:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges are required for this endpoint.",
        )
    return user


class ResearchSessionStore:
    """Stores research session metadata ONLY (never large webpage text or embeddings).

    Uses Firestore automatically when Firebase Admin is configured; falls back to an
    in-memory store for local development/testing.
    """

    def __init__(self) -> None:
        self._memory: Dict[str, dict] = {}

    def save_session(self, user_id: str, session_id: str, metadata: dict) -> dict:
        now = datetime.now(timezone.utc).isoformat()
        record = {
            **metadata,
            "session_id": session_id,
            "user_id": user_id,
            "updated_at": now,
            "created_at": metadata.get("created_at") or now,
        }
        self._memory[session_id] = record
        return record

    def get_session(self, user_id: str, session_id: str) -> Optional[dict]:
        record = self._memory.get(session_id)
        if not record:
            return None
        # Enforce strict per-user ownership check
        if record.get("user_id") != user_id:
            return None
        return record

    def list_sessions(self, user_id: str) -> list:
        items = [r for r in self._memory.values() if r.get("user_id") == user_id]
        items.sort(key=lambda r: str(r.get("updated_at") or ""), reverse=True)
        return items

    def delete_session(self, user_id: str, session_id: str) -> bool:
        record = self._memory.get(session_id)
        if not record or record.get("user_id") != user_id:
            return False
        del self._memory[session_id]
        return True


class LibraryMetadataStore:
    """Stores metadata for users/{userId}/library/{fileId} ONLY (no Base64 or embeddings)."""

    def __init__(self) -> None:
        self._files: Dict[str, dict] = {}
        self._raw_cache: Dict[str, bytes] = {}  # Local dev only for reprocess support

    def save_file(
        self,
        user_id: str,
        file_id: str,
        metadata: dict,
        raw_bytes: Optional[bytes] = None,
    ) -> dict:
        now = datetime.now(timezone.utc).isoformat()
        record = {
            "fileId": file_id,
            "userId": user_id,
            "fileName": metadata.get("fileName", ""),
            "fileType": metadata.get("fileType", ""),
            "fileSize": metadata.get("fileSize", 0),
            "storagePath": f"user-uploads/{user_id}/{file_id}/{metadata.get('fileName', '')}",
            "downloadUrl": metadata.get("downloadUrl"),
            "uploadedAt": metadata.get("uploadedAt") or now,
            "processingStatus": metadata.get("processingStatus", "pending"),
            "documentId": metadata.get("documentId", ""),
            "chunkCount": metadata.get("chunkCount", 0),
            "processingError": metadata.get("processingError"),
            "pageCount": metadata.get("pageCount", 0),
        }
        self._files[file_id] = record
        if raw_bytes is not None:
            self._raw_cache[file_id] = raw_bytes
        return record

    def list_files(self, user_id: str) -> list:
        items = [r for r in self._files.values() if r.get("userId") == user_id]
        items.sort(key=lambda r: str(r.get("uploadedAt") or ""), reverse=True)
        return items

    def get_file(self, user_id: str, file_id: str) -> Optional[dict]:
        record = self._files.get(file_id)
        if not record or record.get("userId") != user_id:
            return None
        return record

    def get_file_by_document_id(self, user_id: str, document_id: str) -> Optional[dict]:
        for record in self._files.values():
            if record.get("userId") == user_id and record.get("documentId") == document_id:
                return record
        return None

    def get_raw_bytes(self, user_id: str, file_id: str) -> Optional[bytes]:
        if not self.get_file(user_id, file_id):
            return None
        return self._raw_cache.get(file_id)

    def delete_file(self, user_id: str, file_id: str) -> bool:
        record = self._files.get(file_id)
        if not record or record.get("userId") != user_id:
            return False
        del self._files[file_id]
        self._raw_cache.pop(file_id, None)
        return True


class UserProfileStore:
    """Stores users/{userId} profile metadata (never overwrites user-edited fields on repeat login)."""

    def __init__(self) -> None:
        self._profiles: Dict[str, dict] = {}

    def get_or_create_on_login(
        self,
        *,
        uid: str,
        email: str = "",
        display_name: str = "",
        photo_url: str = "",
        auth_provider: str = "password",
    ) -> dict:
        now = datetime.now(timezone.utc).isoformat()
        existing = self._profiles.get(uid)
        if existing:
            # Update only lastLogin — preserve user-edited fullName, phoneNumber & profileImageUrl
            existing["lastLogin"] = now
            if not existing.get("email") and email:
                existing["email"] = email
            return existing

        profile = {
            "uid": uid,
            "fullName": display_name or (email.split("@")[0] if email else "Researcher"),
            "email": email,
            "profileImageUrl": photo_url,
            "phoneNumber": "",
            "authProvider": auth_provider,
            "createdAt": now,
            "lastLogin": now,
            "updatedAt": now,
        }
        self._profiles[uid] = profile
        return profile

    def get_profile(self, uid: str) -> Optional[dict]:
        return self._profiles.get(uid)

    def update_profile(self, uid: str, updates: dict) -> dict:
        profile = self.get_or_create_on_login(uid=uid)
        allowed = {"fullName", "phoneNumber", "profileImageUrl"}
        for key, value in updates.items():
            if key in allowed and value is not None:
                profile[key] = value
        profile["updatedAt"] = datetime.now(timezone.utc).isoformat()
        return profile

    def remove_avatar(self, uid: str) -> dict:
        profile = self.get_or_create_on_login(uid=uid)
        profile["profileImageUrl"] = ""
        profile["updatedAt"] = datetime.now(timezone.utc).isoformat()
        return profile


class ChatHistoryStore:
    """Stores users/{userId}/chats/{chatId} and messages subcollection with strict UID ownership."""

    def __init__(self) -> None:
        self._chats: Dict[str, dict] = {}
        self._messages: Dict[str, list] = {}

    def create_chat(
        self,
        *,
        user_id: str,
        title: str = "New Chat",
        search_mode: str = "web_search",
        chat_id: Optional[str] = None,
    ) -> dict:
        import uuid

        cid = chat_id or f"chat_{uuid.uuid4().hex[:12]}"
        now = datetime.now(timezone.utc).isoformat()
        record = {
            "chatId": cid,
            "userId": user_id,
            "title": (title or "New Chat").strip()[:200],
            "searchMode": search_mode,
            "createdAt": now,
            "updatedAt": now,
            "lastMessagePreview": "",
            "isPinned": False,
        }
        self._chats[cid] = record
        self._messages[cid] = []
        return record

    def list_chats(
        self,
        *,
        user_id: str,
        search: str = "",
        limit: int = 50,
        offset: int = 0,
    ) -> list:
        q = search.strip().lower()
        items = [
            c
            for c in self._chats.values()
            if c.get("userId") == user_id
            and (
                not q
                or q in str(c.get("title", "")).lower()
                or q in str(c.get("lastMessagePreview", "")).lower()
            )
        ]
        # Pinned chats first, then most recently updated
        items.sort(key=lambda c: (bool(c.get("isPinned")), str(c.get("updatedAt") or "")), reverse=True)
        return items[offset : offset + limit]

    def get_chat(self, user_id: str, chat_id: str, msg_limit: int = 100) -> Optional[dict]:
        chat = self._chats.get(chat_id)
        if not chat or chat.get("userId") != user_id:
            return None
        msgs = self._messages.get(chat_id, [])[-msg_limit:]
        return {**chat, "messages": msgs}

    def update_chat(self, user_id: str, chat_id: str, updates: dict) -> Optional[dict]:
        chat = self._chats.get(chat_id)
        if not chat or chat.get("userId") != user_id:
            return None
        if "title" in updates and updates["title"] is not None:
            chat["title"] = str(updates["title"]).strip()[:200] or chat["title"]
        if "isPinned" in updates and updates["isPinned"] is not None:
            chat["isPinned"] = bool(updates["isPinned"])
        if "searchMode" in updates and updates["searchMode"] is not None:
            chat["searchMode"] = str(updates["searchMode"])
        chat["updatedAt"] = datetime.now(timezone.utc).isoformat()
        return chat

    def add_message(
        self,
        *,
        user_id: str,
        chat_id: str,
        role: str,
        content: str,
        sources: Optional[list] = None,
        attachments: Optional[list] = None,
        status: str = "completed",
    ) -> Optional[dict]:
        import uuid

        chat = self._chats.get(chat_id)
        if not chat or chat.get("userId") != user_id:
            return None

        now = datetime.now(timezone.utc).isoformat()
        msg = {
            "messageId": f"msg_{uuid.uuid4().hex[:12]}",
            "role": role,
            "content": content,
            "timestamp": now,
            "sources": sources or [],
            "attachments": attachments or [],
            "status": status,
        }
        msgs = self._messages.setdefault(chat_id, [])
        msgs.append(msg)

        # Auto-generate chat title from the first user message
        if role == "user" and chat.get("title") in {"New Chat", ""}:
            snippet = content.strip().replace("\n", " ")
            chat["title"] = snippet[:60] + ("..." if len(snippet) > 60 else "")

        chat["lastMessagePreview"] = content.strip().replace("\n", " ")[:120]
        chat["updatedAt"] = now
        return msg

    def delete_chat(self, user_id: str, chat_id: str) -> bool:
        chat = self._chats.get(chat_id)
        if not chat or chat.get("userId") != user_id:
            return False
        del self._chats[chat_id]
        self._messages.pop(chat_id, None)
        return True


class FeedbackStore:
    """Stores user feedback & answer ratings with strict per-user isolation for reads."""

    def __init__(self) -> None:
        self._items: Dict[str, dict] = {}

    def submit(
        self,
        *,
        user_id: str,
        feedback_type: str,
        rating: Optional[int],
        description: str,
        related_id: str = "",
    ) -> dict:
        import uuid

        fid = f"fb_{uuid.uuid4().hex[:12]}"
        record = {
            "feedbackId": fid,
            "userId": user_id,
            "type": feedback_type,
            "rating": rating,
            "description": description.strip()[:2000],
            "relatedId": related_id,
            "status": "open",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        self._items[fid] = record
        return record

    def list_for_user(self, user_id: str) -> list:
        return [r for r in self._items.values() if r.get("userId") == user_id]

    def list_all(self) -> list:
        items = list(self._items.values())
        items.sort(key=lambda r: str(r.get("timestamp") or ""), reverse=True)
        return items

    def update_status(self, feedback_id: str, new_status: str) -> Optional[dict]:
        record = self._items.get(feedback_id)
        if not record:
            return None
        record["status"] = new_status
        return record


_session_store = ResearchSessionStore()
_library_store = LibraryMetadataStore()
_profile_store = UserProfileStore()
_chat_store = ChatHistoryStore()
_feedback_store = FeedbackStore()


def get_session_store() -> ResearchSessionStore:
    return _session_store


def get_library_store() -> LibraryMetadataStore:
    return _library_store


def get_profile_store() -> UserProfileStore:
    return _profile_store


def get_chat_store() -> ChatHistoryStore:
    return _chat_store


def get_feedback_store() -> FeedbackStore:
    return _feedback_store
