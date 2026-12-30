import asyncio
import json
import uuid
from contextlib import suppress

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import StreamingResponse

from app.agent.runner import AgentUnavailableError, ensure_agent_configured
from app.api.dependencies import get_auth_context
from app.core.config import settings
from app.db.session import get_db_session
from app.schemas.conversations import (
    ChatMessageRequest,
    ChatTurnResponse,
    ConversationCreate,
    ConversationResponse,
    ImageAttachmentResponse,
    MessageResponse,
)
from app.services.auth import AuthContext
from app.services.conversations import (
    ConversationServiceError,
    create_conversation,
    get_conversation,
    list_conversations,
    list_messages,
    send_message,
)
from app.services.documents import DocumentServiceError, upload_leaf_image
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


@router.post(
    "/{conversation_id}/images",
    response_model=ImageAttachmentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def post_conversation_image(
    conversation_id: uuid.UUID,
    file: UploadFile = File(...),
    context: AuthContext = Depends(get_auth_context),
    session: AsyncSession = Depends(get_db_session),
) -> ImageAttachmentResponse:
    content = await file.read(settings.max_leaf_image_bytes + 1)
    try:
        document = await upload_leaf_image(
            session,
            context,
            conversation_id=conversation_id,
            filename=file.filename or "",
            content_type=file.content_type,
            content=content,
        )
    except DocumentServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=error.detail) from error
    return ImageAttachmentResponse(
        id=document.id,
        filename=document.filename,
        content_type=document.content_type,
    )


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


@router.post("/{conversation_id}/messages/stream")
async def post_message_stream(
    conversation_id: uuid.UUID,
    payload: ChatMessageRequest,
    background_tasks: BackgroundTasks,
    context: AuthContext = Depends(get_auth_context),
    session: AsyncSession = Depends(get_db_session),
) -> StreamingResponse:
    try:
        ensure_agent_configured()
        await get_conversation(session, context, conversation_id)
    except AgentUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except ConversationServiceError as error:
        _raise_service_error(error)

    events: asyncio.Queue[dict[str, object] | None] = asyncio.Queue()

    async def emit(event: dict[str, object]) -> None:
        await events.put(event)

    async def run_turn() -> None:
        try:
            turn = await send_message(
                session,
                context,
                conversation_id,
                payload,
                progress_sink=emit,
            )
            if turn.review_due:
                background_tasks.add_task(
                    review_conversation_memory,
                    context.tenant_id,
                    context.user_id,
                    conversation_id,
                )
            await events.put(
                {"type": "final", "turn": turn.response.model_dump(mode="json")}
            )
        except ConversationServiceError as error:
            await events.put(
                {"type": "error", "status_code": error.status_code, "message": error.detail}
            )
        except Exception:
            await events.put(
                {
                    "type": "error",
                    "status_code": 500,
                    "message": "The reply could not be completed. Please try again.",
                }
            )
        finally:
            await events.put(None)

    async def stream_events():
        task = asyncio.create_task(run_turn())
        try:
            while True:
                event = await events.get()
                if event is None:
                    break
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        finally:
            if not task.done():
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task

    return StreamingResponse(
        stream_events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        background=background_tasks,
    )
