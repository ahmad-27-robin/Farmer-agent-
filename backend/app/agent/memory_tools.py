import json
import uuid
from dataclasses import dataclass
from typing import Literal

from agents import RunContextWrapper, function_tool

from app.services.memory_store import MemoryEditRequest, MemoryFileStore
from app.services.past_conversations import search_past_conversations


@dataclass(frozen=True)
class FarmerAgentContext:
    tenant_id: uuid.UUID
    user_id: uuid.UUID
    conversation_id: uuid.UUID
    memory_store: MemoryFileStore


@function_tool
async def manage_memory(
    ctx: RunContextWrapper[FarmerAgentContext],
    target: Literal["user", "memory"],
    operations_json: str,
) -> str:
    """Add, patch, or remove concise memory entries in USER.md or MEMORY.md.

    target is 'user' for USER.md preferences or 'memory' for workspace MEMORY.md.
    operations_json must be a JSON array. Add/remove items use
    {"action":"add|remove","content":"exact entry text"}; patch uses
    {"action":"patch","old_text":"exact existing entry","new_text":"replacement"}.
    The memory service checks duplicates, safety, exact patch targets, and size limits.
    """
    try:
        request = MemoryEditRequest.model_validate_json(
            json.dumps({"target": target, "operations": json.loads(operations_json)})
        )
    except (ValueError, TypeError) as error:
        return json.dumps({"ok": False, "reason": f"Invalid operation format: {error}"})

    result = await ctx.context.memory_store.edit(
        ctx.context.tenant_id,
        ctx.context.user_id,
        request,
    )
    return json.dumps(result, ensure_ascii=False)


@function_tool
async def search_conversation_history(
    ctx: RunContextWrapper[FarmerAgentContext],
    query: str,
) -> str:
    """Search this farmer's earlier saved conversations when past details matter."""
    results = await search_past_conversations(
        tenant_id=ctx.context.tenant_id,
        user_id=ctx.context.user_id,
        current_conversation_id=ctx.context.conversation_id,
        query=query,
    )
    return json.dumps(results, ensure_ascii=False)
