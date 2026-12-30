from fastapi import APIRouter

from app.api.v1.endpoints import auth, conversations, documents, farms, memory, voice

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(farms.router)
api_router.include_router(conversations.router)
api_router.include_router(memory.router)
api_router.include_router(documents.router)
api_router.include_router(voice.router)


@api_router.get("/health", tags=["health"])
async def api_health_check() -> dict[str, str]:
    return {"status": "ok"}
