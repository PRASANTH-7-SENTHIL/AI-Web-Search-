"""Master API router aggregating all feature route modules under /api."""

from fastapi import APIRouter

from app.api.routes import agent, ai, chat, chats, documents, health, library, monitoring, profile, research, retrieval, search

api_router = APIRouter()
api_router.include_router(health.router, tags=["Health"])
api_router.include_router(monitoring.router)
api_router.include_router(agent.router, tags=["Agent"])
api_router.include_router(profile.router, tags=["Profile"])
api_router.include_router(chats.router, tags=["Chats"])
api_router.include_router(ai.router, tags=["AI"])
api_router.include_router(search.router, tags=["Search"])
api_router.include_router(research.router, tags=["Research"])
api_router.include_router(documents.router, tags=["Documents"])
api_router.include_router(library.router, tags=["Library"])
api_router.include_router(retrieval.router, tags=["Retrieval"])
api_router.include_router(chat.router, tags=["Chat"])
