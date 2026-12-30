import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_auth_context
from app.core.config import settings
from app.db.session import get_db_session
from app.models.auth import UserProfile
from app.schemas.voice import (
    VoiceImageAttachmentResponse,
    VoiceSessionEndResponse,
    VoiceSessionRequest,
    VoiceSessionResponse,
)
from app.services.auth import AuthContext
from app.services.conversations import ConversationServiceError, get_conversation
from app.services.documents import (
    DocumentServiceError,
    delete_document,
    upload_leaf_image,
)
from app.services.voice_sessions import VoiceSessionError, voice_session_manager

router = APIRouter(prefix="/conversations/{conversation_id}/voice", tags=["voice"])


@router.post("/session", response_model=VoiceSessionResponse)
async def create_voice_session(
    conversation_id: uuid.UUID,
    payload: VoiceSessionRequest,
    context: AuthContext = Depends(get_auth_context),
    session: AsyncSession = Depends(get_db_session),
) -> VoiceSessionResponse:
    try:
        await get_conversation(session, context, conversation_id)
        profile = await session.get(UserProfile, context.user_id)
        session_id, answer_sdp = await voice_session_manager.create_session(
            sdp_offer=payload.sdp,
            context=context,
            conversation_id=conversation_id,
            language=profile.preferred_language if profile else "en",
        )
    except ConversationServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=error.detail) from error
    except VoiceSessionError as error:
        raise HTTPException(status_code=error.status_code, detail=error.detail) from error
    return VoiceSessionResponse(session_id=session_id, sdp=answer_sdp)


@router.post(
    "/session/{session_id}/images",
    response_model=VoiceImageAttachmentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_voice_image(
    conversation_id: uuid.UUID,
    session_id: str,
    file: UploadFile = File(...),
    context: AuthContext = Depends(get_auth_context),
    session: AsyncSession = Depends(get_db_session),
) -> VoiceImageAttachmentResponse:
    content = await file.read(settings.max_leaf_image_bytes + 1)
    try:
        image = await upload_leaf_image(
            session,
            context,
            conversation_id=conversation_id,
            filename=file.filename or "",
            content_type=file.content_type,
            content=content,
        )
    except DocumentServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=error.detail) from error
    try:
        attachment_number = await voice_session_manager.add_image(
            session_id=session_id,
            context=context,
            conversation_id=conversation_id,
            document_id=image.id,
        )
    except VoiceSessionError as error:
        await delete_document(session, context, image.id)
        raise HTTPException(status_code=error.status_code, detail=error.detail) from error
    return VoiceImageAttachmentResponse(
        id=image.id,
        filename=image.filename,
        content_type=image.content_type,
        attachment_number=attachment_number,
    )


@router.delete(
    "/session/{session_id}/images/{image_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_voice_image(
    conversation_id: uuid.UUID,
    session_id: str,
    image_id: uuid.UUID,
    context: AuthContext = Depends(get_auth_context),
) -> Response:
    try:
        await voice_session_manager.remove_image(
            session_id=session_id,
            context=context,
            conversation_id=conversation_id,
            document_id=image_id,
        )
    except VoiceSessionError as error:
        raise HTTPException(status_code=error.status_code, detail=error.detail) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/session/{session_id}",
    response_model=VoiceSessionEndResponse,
    status_code=status.HTTP_200_OK,
)
async def close_voice_session(
    conversation_id: uuid.UUID,
    session_id: str,
    context: AuthContext = Depends(get_auth_context),
) -> VoiceSessionEndResponse:
    try:
        await voice_session_manager.end_session(
            session_id=session_id,
            context=context,
            conversation_id=conversation_id,
        )
    except VoiceSessionError as error:
        raise HTTPException(status_code=error.status_code, detail=error.detail) from error
    return VoiceSessionEndResponse(status="closed")
