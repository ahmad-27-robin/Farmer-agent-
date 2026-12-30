import asyncio
import json
import logging
import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from openai import APIError, APIStatusError, AsyncOpenAI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.memory_tools import AttachedLeafImage
from app.core.config import settings
from app.db.session import AsyncSessionFactory
from app.models.documents import Document
from app.models.vision import MessageAttachment
from app.repositories.auth import AuthRepository
from app.schemas.conversations import ChatMessageRequest
from app.services.auth import AuthContext
from app.services.conversations import (
    ConversationServiceError,
    get_conversation,
    send_message,
)
from app.services.documents import DocumentServiceError, delete_document
from app.services.memory_review import review_conversation_memory

logger = logging.getLogger(__name__)
_CITATION_MARKER = re.compile(r"\s*\[[SD]\d+\]")
_FARMER_TOOL_NAME = "ask_farmer_assistant"


class VoiceSessionError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


@dataclass
class ActiveVoiceSession:
    session_id: str
    tenant_id: uuid.UUID
    user_id: uuid.UUID
    auth_session_id: uuid.UUID
    conversation_id: uuid.UUID
    language: str
    role: str = "owner"
    connection_ready: asyncio.Event = field(default_factory=asyncio.Event)
    closed: asyncio.Event = field(default_factory=asyncio.Event)
    call_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    call_results: dict[str, str] = field(default_factory=dict)
    images: list[AttachedLeafImage] = field(default_factory=list)
    connection: Any | None = None
    task: asyncio.Task[None] | None = None
    error: str | None = None


class VoiceSessionManager:
    """Owns authenticated, server-side tool bridges for browser Live sessions."""

    def __init__(self) -> None:
        self._sessions: dict[str, ActiveVoiceSession] = {}
        self._lock = asyncio.Lock()

    @staticmethod
    def _on_sideband_reconnecting(event: Any) -> None:
        logger.warning(
            "Reconnecting Live sideband (attempt %s/%s, close code %s)",
            event.attempt,
            event.max_attempts,
            event.close_code,
        )
        return None

    @staticmethod
    def _session_config(language: str) -> dict[str, Any]:
        spoken_language = "Urdu" if language == "ur" else "English"
        instructions = (
            f"You are the spoken voice interface for a farming assistant. Speak in {spoken_language}. "
            "Keep spoken responses brief and natural. For every farmer utterance, including short follow-ups "
            "and greetings, call ask_farmer_assistant and speak its "
            "answer without adding unsupported claims. The backend applies the application's tenant "
            "permissions, memory rules, citations, and farming guidance. Do not claim a diagnosis is "
            "confirmed. Do not provide weather services. If the farmer attached photos to this call, "
            "the backend will provide their current 1-based indices; include the relevant index or indices "
            "in the tool call for image questions. You cannot see image bytes directly. Ask a short clarifying "
            "question through the backend when needed."
        )
        return {
            "model": settings.openai_live_model,
            "instructions": instructions,
            "speech_eagerness": "high",
            "input": [
                {
                    "type": "message",
                    "role": "developer",
                    "content": [
                        {
                            "type": "input_text",
                            "text": f"Greet the farmer briefly in {spoken_language}, then pause and listen.",
                        }
                    ],
                }
            ],
            "audio": {"output": {"voice": "marin"}},
            "delegation": {
                "type": "responses",
                "responses": {
                    "model": settings.openai_chat_model,
                    "instructions": (
                        "Route every farmer utterance through the ask_farmer_assistant function. "
                        "For photo questions, pass the relevant current 1-based photo number(s) in "
                        "attachment_numbers; pass an empty array when no photo is relevant. "
                        "Do not invent user, tenant, conversation, document, or filesystem identifiers."
                    ),
                    "tools": [
                        {
                            "type": "function",
                            "name": _FARMER_TOOL_NAME,
                            "description": (
                                "Ask the authenticated farmer-assistant backend to answer a farming question "
                                "using this conversation's authorized history, memory, documents, and research tools."
                            ),
                            "parameters": {
                                "type": "object",
                                "properties": {
                                    "query": {
                                        "type": "string",
                                        "description": "The farmer's current request, faithfully transcribed.",
                                    },
                                    "attachment_numbers": {
                                        "type": "array",
                                        "items": {"type": "integer"},
                                        "description": "Current voice-call photo indices, 1-based; use [] when no photo is relevant.",
                                    },
                                },
                                "required": ["query", "attachment_numbers"],
                                "additionalProperties": False,
                            },
                            "strict": True,
                        }
                    ],
                    "tool_choice": "auto",
                    "parallel_tool_calls": False,
                },
            },
        }

    async def create_session(
        self,
        *,
        sdp_offer: str,
        context: AuthContext,
        conversation_id: uuid.UUID,
        language: str,
    ) -> tuple[str, str]:
        if not sdp_offer.strip():
            raise VoiceSessionError(422, "A WebRTC offer is required")
        key = settings.openai_api_key.get_secret_value().strip() if settings.openai_api_key else ""
        if not key:
            raise VoiceSessionError(503, "Voice chat is not configured yet")

        async with self._lock:
            if any(
                active.user_id == context.user_id
                and active.conversation_id == conversation_id
                and not active.closed.is_set()
                for active in self._sessions.values()
            ):
                raise VoiceSessionError(409, "A voice session is already active in this conversation")

        try:
            async with AsyncOpenAI(api_key=key, max_retries=0) as client:
                created = await client.live.create(
                    session=self._session_config(language),
                    transport={"type": "webrtc", "sdp": sdp_offer},
                    timeout=35.0,
                )
        except APIStatusError as error:
            logger.warning("Live voice session creation failed with HTTP %s", error.status_code)
            raise VoiceSessionError(
                502, "The voice service could not start a session. Check Live model access and try again."
            ) from error
        except APIError as error:
            logger.warning("Live voice session creation failed")
            raise VoiceSessionError(502, "The voice service could not start a session") from error
        except Exception as error:
            logger.exception("Unexpected Live voice session setup failure")
            raise VoiceSessionError(502, "The voice service could not start a session") from error

        session_id = getattr(created.session, "id", None)
        answer_sdp = getattr(created.transport, "sdp", None)
        if not session_id or not answer_sdp:
            raise VoiceSessionError(502, "The voice service returned an incomplete WebRTC answer")

        active = ActiveVoiceSession(
            session_id=session_id,
            tenant_id=context.tenant_id,
            user_id=context.user_id,
            auth_session_id=context.session_id,
            conversation_id=conversation_id,
            language=language,
            role=context.role,
        )
        async with self._lock:
            self._sessions[session_id] = active
        active.task = asyncio.create_task(self._serve_sideband(active, key))
        try:
            await asyncio.wait_for(active.connection_ready.wait(), timeout=12.0)
        except TimeoutError as error:
            await self._forget_session(active)
            raise VoiceSessionError(502, "The voice backend could not connect to its secure tool channel") from error
        if active.error:
            await self._forget_session(active)
            raise VoiceSessionError(502, "The voice backend could not connect to its secure tool channel")
        return session_id, answer_sdp

    async def add_image(
        self,
        *,
        session_id: str,
        context: AuthContext,
        conversation_id: uuid.UUID,
        document_id: uuid.UUID,
    ) -> int:
        active = await self._get_owned_session(session_id, context, conversation_id)
        async with active.call_lock:
            for index, image in enumerate(active.images, start=1):
                if image.document_id == document_id:
                    return index
            if len(active.images) >= 3:
                raise VoiceSessionError(422, "Attach up to three photos during a voice session")
            async with AsyncSessionFactory() as session:
                image = await session.scalar(
                    select(Document).where(
                        Document.id == document_id,
                        Document.tenant_id == context.tenant_id,
                        Document.uploaded_by_user_id == context.user_id,
                        Document.conversation_id == conversation_id,
                        Document.scope == "conversation",
                        Document.asset_type == "image",
                    )
                )
                if image is None:
                    raise VoiceSessionError(404, "Voice photo not found")
                active.images.append(
                    AttachedLeafImage(
                        document_id=image.id,
                        filename=image.filename,
                        content_type=image.content_type,
                        storage_key=image.storage_key,
                    )
                )
            await self._send_image_context(active)
            return len(active.images)

    async def remove_image(
        self,
        *,
        session_id: str,
        context: AuthContext,
        conversation_id: uuid.UUID,
        document_id: uuid.UUID,
    ) -> None:
        active = await self._get_owned_session(session_id, context, conversation_id)
        async with active.call_lock:
            image_index = next(
                (index for index, image in enumerate(active.images) if image.document_id == document_id),
                None,
            )
            if image_index is None:
                raise VoiceSessionError(404, "Voice photo not found")
            active.images.pop(image_index)
            await self._send_image_context(active)
            await self._delete_if_unattached(context, document_id)

    async def _get_owned_session(
        self,
        session_id: str,
        context: AuthContext,
        conversation_id: uuid.UUID,
    ) -> ActiveVoiceSession:
        async with self._lock:
            active = self._sessions.get(session_id)
        if (
            active is None
            or active.user_id != context.user_id
            or active.tenant_id != context.tenant_id
            or active.conversation_id != conversation_id
        ):
            raise VoiceSessionError(404, "Voice session not found")
        return active

    async def _send_image_context(self, active: ActiveVoiceSession) -> None:
        connection = active.connection
        if connection is None:
            return
        if active.images:
            files = "\n".join(
                f"{index}. private leaf photo"
                for index, _image in enumerate(active.images, start=1)
            )
            content = (
                "The farmer attached these photos to the current voice call. You cannot view their image bytes. "
                "For a photo question, pass the relevant 1-based number(s) in attachment_numbers to "
                f"ask_farmer_assistant.\n{files}"
            )
        else:
            content = "The farmer has removed all photos from the current voice call."
        try:
            await connection.send(
                {
                    "type": "session.thinking.append",
                    "event_id": str(uuid.uuid4()),
                    "delegation_id": None,
                    "content": content,
                }
            )
        except Exception:
            logger.warning("Could not update Live voice context with the current photo list")

    async def _delete_if_unattached(
        self,
        context: AuthContext,
        document_id: uuid.UUID,
    ) -> None:
        try:
            async with AsyncSessionFactory() as session:
                linked_message = await session.scalar(
                    select(MessageAttachment.message_id)
                    .where(
                        MessageAttachment.tenant_id == context.tenant_id,
                        MessageAttachment.document_id == document_id,
                    )
                    .limit(1)
                )
                if linked_message is None:
                    await delete_document(session, context, document_id)
        except DocumentServiceError:
            logger.exception("Could not remove an unlinked voice photo")

    async def _cleanup_unattached_images(self, active: ActiveVoiceSession) -> None:
        async with active.call_lock:
            images = list(active.images)
            active.images.clear()
        context = AuthContext(
            user_id=active.user_id,
            tenant_id=active.tenant_id,
            session_id=active.auth_session_id,
            role=active.role,
        )
        for image in images:
            await self._delete_if_unattached(context, image.document_id)

    @staticmethod
    def _event_dict(event: Any) -> dict[str, Any]:
        if isinstance(event, dict):
            return event
        if hasattr(event, "model_dump"):
            return event.model_dump(mode="json", exclude_none=True)
        if hasattr(event, "to_dict"):
            return event.to_dict()
        return {}

    async def _serve_sideband(self, active: ActiveVoiceSession, api_key: str) -> None:
        try:
            async with AsyncOpenAI(api_key=api_key, max_retries=0) as client:
                async with client.live.sideband.connect(
                    session_id=active.session_id,
                    max_retries=8,
                    initial_delay=1.0,
                    max_delay=15.0,
                    on_reconnecting=self._on_sideband_reconnecting,
                    websocket_connection_options={
                        "ping_interval": 20.0,
                        "ping_timeout": 60.0,
                    },
                ) as connection:
                    active.connection = connection
                    active.connection_ready.set()
                    async for server_event in connection:
                        event = self._event_dict(server_event)
                        event_type = event.get("type")
                        if event_type == "session.closed":
                            break
                        if event_type == "error":
                            details = event.get("error") or {}
                            code = details.get("code") if isinstance(details, dict) else None
                            logger.warning("Live voice sideband received an API error: %s", code or "unknown")
                            await self._send_backend_unavailable(connection)
                            continue
                        nested = event.get("event") if event_type == "response.event" else None
                        if isinstance(nested, dict) and nested.get("type") in {"response.failed", "error"}:
                            response_data = nested.get("response") or {}
                            response_error = nested.get("error") or response_data.get("error") or {}
                            error_code = response_error.get("code") if isinstance(response_error, dict) else None
                            logger.warning("Live delegated response failed: %s", error_code or nested.get("type"))
                            await self._send_backend_unavailable(connection)
                        call = self._function_call_from_event(event)
                        if call:
                            await self._handle_function_call(active, call)
        except asyncio.CancelledError:
            raise
        except Exception:
            active.error = "sideband connection failed"
            logger.exception("Live voice sideband connection failed")
        finally:
            active.connection = None
            active.connection_ready.set()
            try:
                await self._cleanup_unattached_images(active)
            except Exception:
                logger.exception("Voice photo cleanup failed")
            finally:
                active.closed.set()
                async with self._lock:
                    self._sessions.pop(active.session_id, None)

    @staticmethod
    def _function_call_from_event(event: dict[str, Any]) -> dict[str, Any] | None:
        if event.get("type") == "response.event":
            event = event.get("event") or {}
        if event.get("type") != "response.output_item.done":
            return None
        item = event.get("item") or event.get("output_item") or {}
        if item.get("type") != "function_call":
            return None
        return {
            "call_id": item.get("call_id"),
            "name": item.get("name"),
            "arguments": item.get("arguments", "{}"),
        }

    async def _handle_function_call(
        self, active: ActiveVoiceSession, call: dict[str, Any]
    ) -> None:
        call_id = call.get("call_id")
        if not isinstance(call_id, str) or not call_id:
            logger.warning("Live voice function call omitted call_id")
            return
        logger.info("Live voice delegated function received: %s", call.get("name", "unknown"))
        async with active.call_lock:
            output = active.call_results.get(call_id)
            if output is None:
                output = await self._execute_function(active, call)
                active.call_results[call_id] = output
        connection = active.connection
        if connection is None:
            return
        await connection.send(
            {
                "type": "response.item.create",
                "event_id": str(uuid.uuid4()),
                "item": {
                    "type": "function_call_output",
                    "call_id": call_id,
                    "output": output,
                },
            }
        )
        await connection.send(
            {"type": "response.create", "event_id": str(uuid.uuid4())}
        )

    @staticmethod
    async def _send_backend_unavailable(connection: Any) -> None:
        try:
            await connection.send(
                {
                    "type": "session.commentary.append",
                    "event_id": str(uuid.uuid4()),
                    "delegation_id": None,
                    "content": "I couldn't reach the farming assistant for that question. Please try again.",
                }
            )
        except Exception:
            logger.debug("Could not send a spoken Live backend error")

    async def _execute_function(self, active: ActiveVoiceSession, call: dict[str, Any]) -> str:
        if call.get("name") != _FARMER_TOOL_NAME:
            return json.dumps({"error": "This voice action is not available."})
        try:
            arguments = call.get("arguments", "{}")
            if isinstance(arguments, str):
                arguments = json.loads(arguments)
            query = arguments.get("query") if isinstance(arguments, dict) else None
            if not isinstance(query, str) or not query.strip():
                return json.dumps({"error": "Please repeat your question."})
            query = query.strip()[:12_000]
            attachment_numbers = arguments.get("attachment_numbers", [])
            if not isinstance(attachment_numbers, list) or len(attachment_numbers) > 3:
                return json.dumps({"error": "Choose up to three of the photos attached to this call."})
            if any(type(number) is not int for number in attachment_numbers):
                return json.dumps({"error": "Photo references must be numbered indices."})
            if len(set(attachment_numbers)) != len(attachment_numbers):
                return json.dumps({"error": "A photo cannot be attached twice to one voice turn."})
            if any(number < 1 or number > len(active.images) for number in attachment_numbers):
                return json.dumps({"error": "One of those photos is no longer attached to this call."})
            attachment_ids = [
                active.images[number - 1].document_id
                for number in attachment_numbers
            ]

            async with AsyncSessionFactory() as session:
                principal = await AuthRepository(session).get_active_principal(
                    user_id=active.user_id,
                    tenant_id=active.tenant_id,
                    session_id=active.auth_session_id,
                )
                if not principal:
                    return json.dumps({"error": "Your sign-in session has expired. Please sign in again."})
                user_session = principal[4]
                if user_session.expires_at <= datetime.now(UTC):
                    return json.dumps({"error": "Your sign-in session has expired. Please sign in again."})
                context = AuthContext(
                    user_id=active.user_id,
                    tenant_id=active.tenant_id,
                    session_id=active.auth_session_id,
                    role=principal[3].role,
                )
                turn = await send_message(
                    session,
                    context,
                    active.conversation_id,
                    ChatMessageRequest(
                        content=query,
                        language=active.language,
                        attachment_ids=attachment_ids,
                    ),
                    input_type="voice",
                )
            if turn.review_due:
                asyncio.create_task(
                    review_conversation_memory(
                        active.tenant_id,
                        active.user_id,
                        active.conversation_id,
                    )
                )
            answer = _CITATION_MARKER.sub("", turn.response.assistant_message.content).strip()
            return json.dumps({"answer": answer}, ensure_ascii=False)
        except (json.JSONDecodeError, TypeError, ValueError):
            return json.dumps({"error": "I couldn't understand that request. Please try again."})
        except ConversationServiceError as error:
            return json.dumps({"error": error.detail}, ensure_ascii=False)
        except Exception:
            logger.exception("Voice tool execution failed")
            return json.dumps({"error": "The farming assistant could not complete that request."})

    async def end_session(
        self,
        *,
        session_id: str,
        context: AuthContext,
        conversation_id: uuid.UUID,
    ) -> None:
        async with self._lock:
            active = self._sessions.get(session_id)
        if (
            active is None
            or active.user_id != context.user_id
            or active.tenant_id != context.tenant_id
            or active.conversation_id != conversation_id
        ):
            raise VoiceSessionError(404, "Voice session not found")
        connection = active.connection
        if connection is not None:
            try:
                await connection.send({"type": "session.close", "event_id": str(uuid.uuid4())})
                await asyncio.wait_for(active.closed.wait(), timeout=8.0)
            except Exception:
                if active.task and not active.task.done():
                    active.task.cancel()
                    try:
                        await active.task
                    except asyncio.CancelledError:
                        pass
        await self._forget_session(active)

    async def _forget_session(self, active: ActiveVoiceSession) -> None:
        async with self._lock:
            self._sessions.pop(active.session_id, None)
        if active.task and not active.task.done():
            active.task.cancel()
            try:
                await active.task
            except asyncio.CancelledError:
                pass


voice_session_manager = VoiceSessionManager()
