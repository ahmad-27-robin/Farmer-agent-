import asyncio
import time
import uuid
from dataclasses import dataclass

from app.services.memory_store import MemoryFileStore, MemorySnapshot

SESSION_SNAPSHOT_TTL_SECONDS = 12 * 60 * 60
MAX_CACHED_SESSIONS = 512


@dataclass(frozen=True)
class _CachedSnapshot:
    snapshot: MemorySnapshot
    expires_at: float


class MemorySessionSnapshots:
    """Keep the prompt's memory snapshot stable for one active conversation session."""

    def __init__(self) -> None:
        self._entries: dict[tuple[uuid.UUID, uuid.UUID, uuid.UUID], _CachedSnapshot] = {}
        self._lock = asyncio.Lock()

    async def get_or_load(
        self,
        *,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        conversation_id: uuid.UUID,
        store: MemoryFileStore,
    ) -> MemorySnapshot:
        key = (tenant_id, user_id, conversation_id)
        now = time.monotonic()
        async with self._lock:
            cached = self._entries.get(key)
            if cached and cached.expires_at > now:
                return cached.snapshot
            if cached:
                self._entries.pop(key, None)

            snapshot = await store.read_snapshot(tenant_id, user_id)
            if len(self._entries) >= MAX_CACHED_SESSIONS:
                oldest_key = min(self._entries, key=lambda item: self._entries[item].expires_at)
                self._entries.pop(oldest_key, None)
            self._entries[key] = _CachedSnapshot(
                snapshot=snapshot,
                expires_at=now + SESSION_SNAPSHOT_TTL_SECONDS,
            )
            return snapshot

    async def end_session(
        self, tenant_id: uuid.UUID, user_id: uuid.UUID, conversation_id: uuid.UUID
    ) -> None:
        async with self._lock:
            self._entries.pop((tenant_id, user_id, conversation_id), None)


memory_session_snapshots = MemorySessionSnapshots()
