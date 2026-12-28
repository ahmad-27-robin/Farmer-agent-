import uuid

from app.core.config import settings
from app.schemas.memory import MemoryFileResponse, MemoryResponse
from app.services.memory_store import MemoryFileStore

memory_file_store = MemoryFileStore(settings.memory_storage_dir)


def _file_response(view) -> MemoryFileResponse:
    return MemoryFileResponse(
        target=view.target,
        content=view.content,
        characters_used=view.characters_used,
        character_limit=view.character_limit,
        warnings=view.warnings,
    )


async def get_memory(*, tenant_id: uuid.UUID, user_id: uuid.UUID) -> MemoryResponse:
    snapshot = await memory_file_store.read_snapshot(tenant_id, user_id)
    return MemoryResponse(
        user=_file_response(snapshot.user_memory),
        workspace=_file_response(snapshot.workspace_memory),
    )


async def clear_memory_file(
    *, tenant_id: uuid.UUID, user_id: uuid.UUID, target: str
) -> MemoryFileResponse:
    view = await memory_file_store.clear(tenant_id, user_id, target)
    return _file_response(view)
