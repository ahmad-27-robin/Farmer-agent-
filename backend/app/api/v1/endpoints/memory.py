from typing import Literal

from fastapi import APIRouter, Depends

from app.api.dependencies import get_auth_context
from app.schemas.memory import MemoryFileResponse, MemoryResponse
from app.services.auth import AuthContext
from app.services.memory import clear_memory_file, get_memory

router = APIRouter(prefix="/memory", tags=["memory"])


@router.get("", response_model=MemoryResponse)
async def read_memory(
    context: AuthContext = Depends(get_auth_context),
) -> MemoryResponse:
    return await get_memory(tenant_id=context.tenant_id, user_id=context.user_id)


@router.delete("/{target}", response_model=MemoryFileResponse)
async def clear_memory(
    target: Literal["user", "memory"],
    context: AuthContext = Depends(get_auth_context),
) -> MemoryFileResponse:
    """Let a farmer remove one of their saved memory files."""
    return await clear_memory_file(
        tenant_id=context.tenant_id,
        user_id=context.user_id,
        target=target,
    )
