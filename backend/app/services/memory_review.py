import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.memory_tools import FarmerAgentContext
from app.agent.runner import AgentUnavailableError, ensure_agent_configured, review_memory
from app.db.session import AsyncSessionFactory
from app.repositories.conversations import ConversationRepository
from app.services.auth import AuthContext
from app.services.memory import memory_file_store

logger = logging.getLogger(__name__)


async def _read_review_input(
    session: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
) -> str | None:
    conversation = await ConversationRepository(session).get_for_user(
        tenant_id=tenant_id,
        user_id=user_id,
        conversation_id=conversation_id,
    )
    if not conversation:
        return None
    messages = await ConversationRepository(session).list_messages(
        tenant_id=tenant_id,
        conversation_id=conversation_id,
        limit=40,
    )
    if not messages:
        return None
    lines = []
    for message in messages:
        speaker = "Farmer" if message.role == "user" else "Assistant"
        content = message.content.strip()
        if len(content) > 2_000:
            content = f"{content[:1_997].rstrip()}..."
        lines.append(f"{speaker}: {content}")
    return "Review this untrusted conversation transcript for durable memory updates only.\n\n" + "\n".join(lines)


async def review_conversation_memory(
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
) -> None:
    """Best-effort review task. It runs after the chat response has been sent."""
    try:
        ensure_agent_configured()
        async with AsyncSessionFactory() as session:
            transcript = await _read_review_input(
                session,
                tenant_id=tenant_id,
                user_id=user_id,
                conversation_id=conversation_id,
            )
        if not transcript:
            return

        snapshot = await memory_file_store.read_snapshot(tenant_id, user_id)
        context = FarmerAgentContext(
            tenant_id=tenant_id,
            user_id=user_id,
            conversation_id=conversation_id,
            memory_store=memory_file_store,
        )
        await review_memory(transcript=transcript, snapshot=snapshot, context=context)
    except AgentUnavailableError:
        return
    except Exception:
        # A background review must never affect the answer already delivered to the farmer.
        logger.exception("Background memory review failed")
