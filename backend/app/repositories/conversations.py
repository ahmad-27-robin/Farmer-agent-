import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.messaging import Conversation, Message


class ConversationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_for_user(
        self, *, tenant_id: uuid.UUID, user_id: uuid.UUID
    ) -> list[Conversation]:
        result = await self.session.scalars(
            select(Conversation)
            .where(
                Conversation.tenant_id == tenant_id,
                Conversation.created_by_user_id == user_id,
                Conversation.status == "active",
            )
            .order_by(Conversation.updated_at.desc())
            .limit(100)
        )
        return list(result.all())

    async def get_for_user(
        self, *, tenant_id: uuid.UUID, user_id: uuid.UUID, conversation_id: uuid.UUID
    ) -> Conversation | None:
        result = await self.session.execute(
            select(Conversation).where(
                Conversation.tenant_id == tenant_id,
                Conversation.created_by_user_id == user_id,
                Conversation.id == conversation_id,
                Conversation.status == "active",
            )
        )
        return result.scalar_one_or_none()

    async def list_messages(
        self,
        *,
        tenant_id: uuid.UUID,
        conversation_id: uuid.UUID,
        limit: int = 100,
    ) -> list[Message]:
        result = await self.session.scalars(
            select(Message)
            .where(
                Message.tenant_id == tenant_id,
                Message.conversation_id == conversation_id,
                Message.role.in_(("user", "assistant")),
            )
            .order_by(Message.created_at.desc())
            .limit(max(1, min(limit, 100)))
        )
        return list(reversed(result.all()))

    async def count_user_messages(self, *, tenant_id: uuid.UUID, conversation_id: uuid.UUID) -> int:
        result = await self.session.execute(
            select(func.count(Message.id)).where(
                Message.tenant_id == tenant_id,
                Message.conversation_id == conversation_id,
                Message.role == "user",
            )
        )
        return int(result.scalar_one())

    async def get_recent_messages(
        self, *, tenant_id: uuid.UUID, conversation_id: uuid.UUID, limit: int = 14
    ) -> list[Message]:
        result = await self.session.scalars(
            select(Message)
            .where(
                Message.tenant_id == tenant_id,
                Message.conversation_id == conversation_id,
                Message.role.in_(("user", "assistant")),
            )
            .order_by(Message.created_at.desc())
            .limit(max(1, min(limit, 30)))
        )
        return list(reversed(result.all()))
