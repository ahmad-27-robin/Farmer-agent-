import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_auth_context
from app.db.session import get_db_session
from app.schemas.conversations import (
    ChatMessageRequest,
    ChatTurnResponse,
    ConversationCreate,
    ConversationResponse,
    MessageResponse,
)
from app.services.auth import AuthContext
from app.services.conversations import (
    ConversationServiceError,
    create_conversation,
    list_conversations,
    list_messages,
    send_message,
)
from app.services.memory_review import review_conversation_memory

router = APIRouter(prefix="/conversations", tags=["conversations"])


def _raise_service_error(error: ConversationServiceError) -> None:
    raise HTTPException(status_code=error.status_code, detail=error.detail) from error


@router.post("", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
async def post_conversation(
    payload: ConversationCreate = ConversationCreate(),
    context: AuthContext = Depends(get_auth_context),
    session: AsyncSession = Depends(get_db_session),
) -> ConversationResponse:
    return await create_conversation(session, context, payload)


@router.get("", response_model=list[ConversationResponse])
async def get_conversations(
    context: AuthContext = Depends(get_auth_context),
    session: AsyncSession = Depends(get_db_session),
) -> list[ConversationResponse]:
    return await list_conversations(session, context)


@router.get("/{conversation_id}/messages", response_model=list[MessageResponse])
async def get_messages(
    conversation_id: uuid.UUID,
    context: AuthContext = Depends(get_auth_context),
    session: AsyncSession = Depends(get_db_session),
) -> list[MessageResponse]:
    try:
        return await list_messages(session, context, conversation_id)
    except ConversationServiceError as error:
        _raise_service_error(error)


@router.post("/{conversation_id}/messages", response_model=ChatTurnResponse)
async def post_message(
    conversation_id: uuid.UUID,
    payload: ChatMessageRequest,
    background_tasks: BackgroundTasks,
    context: AuthContext = Depends(get_auth_context),
    session: AsyncSession = Depends(get_db_session),
) -> ChatTurnResponse:
    try:
        turn = await send_message(session, context, conversation_id, payload)
    except ConversationServiceError as error:
        _raise_service_error(error)

    if turn.review_due:
        background_tasks.add_task(
            review_conversation_memory,
            context.tenant_id,
            context.user_id,
            conversation_id,
        )
    return turn.response
