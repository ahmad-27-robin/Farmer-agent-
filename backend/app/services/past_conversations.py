import uuid
from datetime import datetime

from sqlalchemy import func, literal_column, select

from app.db.session import AsyncSessionFactory
from app.models.messaging import Conversation, Message


async def search_past_conversations(
    *,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    current_conversation_id: uuid.UUID,
    query: str,
    limit: int = 5,
) -> list[dict[str, str]]:
    normalized_query = " ".join(query.split())[:240]
    if len(normalized_query) < 2:
        return []

    config = literal_column("'simple'")
    document = func.to_tsvector(config, Message.content)
    search_query = func.plainto_tsquery(config, normalized_query)
    rank = func.ts_rank(document, search_query)

    async with AsyncSessionFactory() as session:
        result = await session.execute(
            select(Message, Conversation, rank.label("relevance"))
            .join(
                Conversation,
                (Conversation.tenant_id == Message.tenant_id)
                & (Conversation.id == Message.conversation_id),
            )
            .where(
                Message.tenant_id == tenant_id,
                Conversation.created_by_user_id == user_id,
                Conversation.id != current_conversation_id,
                Conversation.status == "active",
                Message.role.in_(("user", "assistant")),
                document.op("@@")(search_query),
            )
            .order_by(rank.desc(), Message.created_at.desc())
            .limit(max(1, min(limit, 5)))
        )

        matches: list[dict[str, str]] = []
        for message, conversation, _relevance in result.all():
            content = message.content.strip()
            if len(content) > 700:
                content = f"{content[:697].rstrip()}..."
            matches.append(
                {
                    "conversation_id": str(conversation.id),
                    "conversation_title": conversation.title or "Farm conversation",
                    "role": message.role,
                    "created_at": message.created_at.isoformat()
                    if isinstance(message.created_at, datetime)
                    else str(message.created_at),
                    "content": content,
                }
            )
        return matches
