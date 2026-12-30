import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_auth_context
from app.db.session import get_db_session
from app.models.auth import UserProfile
from app.schemas.voice import VoiceSessionEndResponse, VoiceSessionRequest, VoiceSessionResponse
from app.services.auth import AuthContext
from app.services.conversations import ConversationServiceError, get_conversation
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
