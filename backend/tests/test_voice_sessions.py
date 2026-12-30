from __future__ import annotations

import json
import uuid
from types import SimpleNamespace

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.api.v1.endpoints import voice as voice_endpoint
from app.agent.memory_tools import AttachedLeafImage, CompletedLeafDiagnosis
from app.core.config import settings
from app.core.security import decode_access_token
from app.db.session import AsyncSessionFactory
from app.models.messaging import Message
from app.schemas.vision import VisionCandidate, VisionPrediction
from app.services import conversations as conversation_service
from app.services.auth import AuthContext
from app.services.document_storage import document_storage
from app.services.memory import memory_file_store
from app.services import voice_sessions as voice_module
from app.services.voice_sessions import (
    ActiveVoiceSession,
    VoiceSessionError,
    voice_session_manager,
)


async def _account(
    client: AsyncClient,
    created_accounts: dict[str, list[uuid.UUID]],
    prefix: str,
) -> tuple[dict[str, str], str, dict[str, str]]:
    registered = await client.post(
        "/api/v1/auth/register",
        json={
            "email": f"{prefix}-{uuid.uuid4().hex}@example.com",
            "password": "correct horse battery staple 2026",
            "display_name": "Voice Test Farmer",
            "tenant_name": f"Voice Workspace {uuid.uuid4().hex[:8]}",
            "preferred_language": "en",
            "preferred_units": "local",
        },
    )
    assert registered.status_code == 201, registered.text
    data = registered.json()
    created_accounts["users"].append(uuid.UUID(data["user"]["id"]))
    created_accounts["tenants"].append(uuid.UUID(data["tenant"]["id"]))
    headers = {"Authorization": f"Bearer {data['access_token']}"}
    conversation = await client.post("/api/v1/conversations", headers=headers)
    assert conversation.status_code == 201, conversation.text
    return headers, conversation.json()["id"], data


@pytest.mark.asyncio
async def test_voice_session_endpoint_is_authenticated_and_conversation_scoped(
    client: AsyncClient,
    created_accounts: dict[str, list[uuid.UUID]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers, conversation_id, _account_data = await _account(client, created_accounts, "voice-session")
    captured = []

    async def fake_create_session(*, sdp_offer, context, conversation_id, language):
        captured.append((sdp_offer, context.user_id, context.tenant_id, conversation_id, language))
        return "live_test_session", "v=0\r\nmock answer"

    monkeypatch.setattr(voice_endpoint.voice_session_manager, "create_session", fake_create_session)
    unauthenticated = await client.post(
        f"/api/v1/conversations/{conversation_id}/voice/session",
        json={"sdp": "v=0\r\nmock offer"},
    )
    assert unauthenticated.status_code == 401

    created = await client.post(
        f"/api/v1/conversations/{conversation_id}/voice/session",
        headers=headers,
        json={"sdp": "v=0\r\nmock offer"},
    )
    assert created.status_code == 200, created.text
    assert created.json() == {"session_id": "live_test_session", "sdp": "v=0\r\nmock answer"}
    assert captured[0][0] == "v=0\r\nmock offer"
    assert captured[0][-1] == "en"


@pytest.mark.asyncio
async def test_voice_tool_uses_existing_agent_and_persists_voice_turn(
    client: AsyncClient,
    created_accounts: dict[str, list[uuid.UUID]],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    headers, conversation_id, account_data = await _account(client, created_accounts, "voice-turn")
    monkeypatch.setattr(memory_file_store, "root", tmp_path / "memory")
    monkeypatch.setattr(conversation_service, "ensure_agent_configured", lambda: None)

    async def fake_agent(*, input_text, snapshot, language, context):
        assert "Farmer: How should I monitor apple scab?" in input_text
        return "Remove badly infected fallen leaves and ask a local extension specialist about severe cases."

    monkeypatch.setattr(conversation_service, "run_farmer_agent", fake_agent)
    claims = decode_access_token(account_data["access_token"])
    active = ActiveVoiceSession(
        session_id="live_test_session",
        tenant_id=uuid.UUID(account_data["tenant"]["id"]),
        user_id=uuid.UUID(account_data["user"]["id"]),
        auth_session_id=uuid.UUID(claims["sid"]),
        conversation_id=uuid.UUID(conversation_id),
        language="en",
    )

    output = await voice_session_manager._execute_function(
        active,
        {
            "name": "ask_farmer_assistant",
            "arguments": json.dumps({"query": "How should I monitor apple scab?"}),
        },
    )
    assert json.loads(output)["answer"].startswith("Remove badly infected")

    history = await client.get(
        f"/api/v1/conversations/{conversation_id}/messages", headers=headers
    )
    assert history.status_code == 200
    assert history.json()[0]["input_type"] == "voice"
    assert history.json()[0]["content"] == "How should I monitor apple scab?"
    assert history.json()[1]["content"].startswith("Remove badly infected")


@pytest.mark.asyncio
async def test_voice_tool_cannot_use_another_users_conversation(
    client: AsyncClient,
    created_accounts: dict[str, list[uuid.UUID]],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    _first_headers, first_conversation, _first_account = await _account(
        client, created_accounts, "voice-first"
    )
    _second_headers, second_conversation, second_account = await _account(
        client, created_accounts, "voice-second"
    )
    monkeypatch.setattr(memory_file_store, "root", tmp_path / "memory")
    monkeypatch.setattr(conversation_service, "ensure_agent_configured", lambda: None)
    claims = decode_access_token(second_account["access_token"])
    active = ActiveVoiceSession(
        session_id="live_test_session",
        tenant_id=uuid.UUID(second_account["tenant"]["id"]),
        user_id=uuid.UUID(second_account["user"]["id"]),
        auth_session_id=uuid.UUID(claims["sid"]),
        conversation_id=uuid.UUID(first_conversation),
        language="en",
    )

    output = await voice_session_manager._execute_function(
        active,
        {"name": "ask_farmer_assistant", "arguments": '{"query":"Show the other conversation"}'},
    )
    assert json.loads(output)["error"] == "Conversation not found"
    async with AsyncSessionFactory() as session:
        messages = await session.scalars(
            select(Message).where(Message.conversation_id == uuid.UUID(second_conversation))
        )
        assert list(messages.all()) == []


@pytest.mark.asyncio
async def test_voice_photo_is_private_until_attached_to_a_voice_turn_and_then_persisted(
    client: AsyncClient,
    created_accounts: dict[str, list[uuid.UUID]],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    headers, conversation_id, account_data = await _account(client, created_accounts, "voice-photo")
    monkeypatch.setattr(memory_file_store, "root", tmp_path / "memory")
    monkeypatch.setattr(document_storage, "root", tmp_path / "uploads")
    monkeypatch.setattr(conversation_service, "ensure_agent_configured", lambda: None)
    claims = decode_access_token(account_data["access_token"])
    session_id = "live_voice_photo_test"
    active = ActiveVoiceSession(
        session_id=session_id,
        tenant_id=uuid.UUID(account_data["tenant"]["id"]),
        user_id=uuid.UUID(account_data["user"]["id"]),
        auth_session_id=uuid.UUID(claims["sid"]),
        conversation_id=uuid.UUID(conversation_id),
        language="en",
    )
    voice_session_manager._sessions[session_id] = active

    async def fake_agent(*, input_text, snapshot, language, context):
        assert len(context.image_attachments) == 1
        assert "leaf.png" in input_text
        prediction = VisionPrediction(
            status="screened",
            crop_label="Apple",
            crop_confidence=0.88,
            crop_candidates=[VisionCandidate(label="Apple", score=0.88)],
            condition_candidates=[VisionCandidate(label="Apple scab", score=0.71)],
            crop_detector="original",
            crop_model_used="Apple",
            model_repository="ixrbhii/multicrop-disease-models",
            model_revision="ac1536cdd3290ba5ab3b6d9c8149638500434e52",
            message="Visual screening candidates only.",
            inference_ms=10,
        )
        context.vision_diagnoses.append(
            CompletedLeafDiagnosis(image=context.image_attachments[0], prediction=prediction)
        )
        return "The screening estimate is Apple scab, not a confirmed diagnosis."

    monkeypatch.setattr(conversation_service, "run_farmer_agent", fake_agent)
    try:
        uploaded = await client.post(
            f"/api/v1/conversations/{conversation_id}/voice/session/{session_id}/images",
            headers=headers,
            files={"file": ("leaf.png", b"\x89PNG\r\n\x1a\nmock leaf", "image/png")},
        )
        assert uploaded.status_code == 201, uploaded.text
        image_id = uploaded.json()["id"]
        assert uploaded.json()["attachment_number"] == 1

        output = await voice_session_manager._execute_function(
            active,
            {
                "name": "ask_farmer_assistant",
                "arguments": json.dumps(
                    {"query": "What is wrong with this leaf?", "attachment_numbers": [1]}
                ),
            },
        )
        assert "Apple scab" in json.loads(output)["answer"]

        history = await client.get(
            f"/api/v1/conversations/{conversation_id}/messages", headers=headers
        )
        assert history.status_code == 200
        assert history.json()[0]["input_type"] == "voice"
        assert history.json()[0]["attachments"][0]["id"] == image_id
        assert history.json()[1]["image_diagnoses"][0]["document_id"] == image_id

        removed = await client.delete(
            f"/api/v1/conversations/{conversation_id}/voice/session/{session_id}/images/{image_id}",
            headers=headers,
        )
        assert removed.status_code == 204
        assert document_storage._path(
            f"{account_data['tenant']['id']}/{image_id}/{image_id}.png"
        ).exists()
    finally:
        voice_session_manager._sessions.pop(session_id, None)


@pytest.mark.asyncio
async def test_unused_voice_photo_is_deleted_when_the_voice_session_closes(
    client: AsyncClient,
    created_accounts: dict[str, list[uuid.UUID]],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    headers, conversation_id, account_data = await _account(client, created_accounts, "voice-photo-cleanup")
    monkeypatch.setattr(document_storage, "root", tmp_path / "uploads")
    claims = decode_access_token(account_data["access_token"])
    active = ActiveVoiceSession(
        session_id="live_cleanup_test",
        tenant_id=uuid.UUID(account_data["tenant"]["id"]),
        user_id=uuid.UUID(account_data["user"]["id"]),
        auth_session_id=uuid.UUID(claims["sid"]),
        conversation_id=uuid.UUID(conversation_id),
        language="en",
    )
    voice_session_manager._sessions[active.session_id] = active
    try:
        uploaded = await client.post(
            f"/api/v1/conversations/{conversation_id}/voice/session/{active.session_id}/images",
            headers=headers,
            files={"file": ("leaf.png", b"\x89PNG\r\n\x1a\nmock leaf", "image/png")},
        )
        assert uploaded.status_code == 201, uploaded.text
        image_id = uploaded.json()["id"]
        path = document_storage._path(
            f"{account_data['tenant']['id']}/{image_id}/{image_id}.png"
        )
        assert path.exists()

        await voice_session_manager._cleanup_unattached_images(active)
        assert not path.exists()
        assert active.images == []
        absent = await client.get(f"/api/v1/documents/{image_id}", headers=headers)
        assert absent.status_code == 404
    finally:
        voice_session_manager._sessions.pop(active.session_id, None)


@pytest.mark.asyncio
async def test_voice_session_end_rejects_foreign_owner() -> None:
    context_owner = uuid.uuid4()
    active = ActiveVoiceSession(
        session_id="live_owned_session",
        tenant_id=uuid.uuid4(),
        user_id=context_owner,
        auth_session_id=uuid.uuid4(),
        conversation_id=uuid.uuid4(),
        language="en",
    )
    voice_session_manager._sessions[active.session_id] = active
    try:
        with pytest.raises(VoiceSessionError) as error:
            await voice_session_manager.end_session(
                session_id=active.session_id,
                context=AuthContext(
                    user_id=uuid.uuid4(),
                    tenant_id=active.tenant_id,
                    session_id=active.auth_session_id,
                    role="owner",
                ),
                conversation_id=active.conversation_id,
            )
        assert error.value.status_code == 404
    finally:
        voice_session_manager._sessions.pop(active.session_id, None)


@pytest.mark.asyncio
async def test_sideband_returns_tool_output_and_deduplicates_call_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeConnection:
        def __init__(self) -> None:
            self.events = []

        async def send(self, event) -> None:
            self.events.append(event)

    active = ActiveVoiceSession(
        session_id="live_test_session",
        tenant_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        auth_session_id=uuid.uuid4(),
        conversation_id=uuid.uuid4(),
        language="en",
        connection=FakeConnection(),
    )
    executions = []

    async def fake_execute(_active, call):
        executions.append(call["call_id"])
        return '{"answer":"Use the existing field guidance."}'

    monkeypatch.setattr(voice_session_manager, "_execute_function", fake_execute)
    call = {"call_id": "call_once", "name": "ask_farmer_assistant", "arguments": "{}"}
    await voice_session_manager._handle_function_call(active, call)
    await voice_session_manager._handle_function_call(active, call)

    assert executions == ["call_once"]
    assert len(active.connection.events) == 4
    assert active.connection.events[0]["type"] == "response.item.create"
    assert active.connection.events[0]["item"]["output"] == '{"answer":"Use the existing field guidance."}'
    assert active.connection.events[1]["type"] == "response.create"


@pytest.mark.asyncio
async def test_sideband_uses_reconnecting_event_iterator(monkeypatch: pytest.MonkeyPatch) -> None:
    captured = {}

    class FakeConnection:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        def __aiter__(self):
            async def events():
                yield {"type": "session.closed"}
            return events()

    class FakeSideband:
        def connect(self, **kwargs):
            captured.update(kwargs)
            return FakeConnection()

    class FakeClient:
        def __init__(self, **_kwargs):
            self.live = SimpleNamespace(sideband=FakeSideband())

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

    monkeypatch.setattr(voice_module, "AsyncOpenAI", FakeClient)
    active = ActiveVoiceSession(
        session_id="live_reconnect_test",
        tenant_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        auth_session_id=uuid.uuid4(),
        conversation_id=uuid.uuid4(),
        language="en",
    )
    manager = voice_module.VoiceSessionManager()
    manager._sessions[active.session_id] = active
    await manager._serve_sideband(active, "test-only-key")

    assert captured["max_retries"] == 8
    assert captured["websocket_connection_options"]["ping_timeout"] == 60.0
    assert callable(captured["on_reconnecting"])
    assert active.closed.is_set()


def test_live_session_config_delegates_farming_work_to_existing_backend() -> None:
    config = voice_session_manager._session_config("ur")
    delegation = config["delegation"]
    tool = delegation["responses"]["tools"][0]
    assert config["model"]
    assert delegation["type"] == "responses"
    assert tool["name"] == "ask_farmer_assistant"
    assert tool["parameters"]["required"] == ["query", "attachment_numbers"]
    assert tool["parameters"]["additionalProperties"] is False
    assert "Urdu" in config["instructions"]


def test_sideband_function_parser_handles_nested_response_events() -> None:
    call = voice_session_manager._function_call_from_event(
        {
            "type": "response.event",
            "event": {
                "type": "response.output_item.done",
                "item": {
                    "type": "function_call",
                    "call_id": "call_test",
                    "name": "ask_farmer_assistant",
                    "arguments": '{"query":"How do I scout for aphids?"}',
                },
            },
        }
    )
    assert call == {
        "call_id": "call_test",
        "name": "ask_farmer_assistant",
        "arguments": '{"query":"How do I scout for aphids?"}',
    }


@pytest.mark.asyncio
async def test_live_session_creation_keeps_server_key_and_forwards_sdp(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from pydantic import SecretStr

    manager = voice_module.VoiceSessionManager()
    captured = {}

    class FakeLive:
        async def create(self, *, session, transport, timeout):
            captured.update(session=session, transport=transport, timeout=timeout)
            return SimpleNamespace(
                session=SimpleNamespace(id="live_created_on_server"),
                transport=SimpleNamespace(sdp="v=0\r\nanswer"),
            )

    class FakeClient:
        def __init__(self, *, api_key, max_retries):
            assert api_key == "server-only-test-key"
            assert max_retries == 0
            self.live = FakeLive()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

    async def fake_sideband(active, _key):
        active.connection_ready.set()

    monkeypatch.setattr(voice_module.settings, "openai_api_key", SecretStr("server-only-test-key"))
    monkeypatch.setattr(voice_module, "AsyncOpenAI", FakeClient)
    monkeypatch.setattr(manager, "_serve_sideband", fake_sideband)
    context = AuthContext(
        user_id=uuid.uuid4(),
        tenant_id=uuid.uuid4(),
        session_id=uuid.uuid4(),
        role="owner",
    )
    session_id, answer_sdp = await manager.create_session(
        sdp_offer="v=0\r\noffer",
        context=context,
        conversation_id=uuid.uuid4(),
        language="en",
    )
    if manager._sessions[session_id].task:
        await manager._sessions[session_id].task

    assert session_id == "live_created_on_server"
    assert answer_sdp == "v=0\r\nanswer"
    assert captured["transport"] == {"type": "webrtc", "sdp": "v=0\r\noffer"}
    assert captured["session"]["model"] == settings.openai_live_model
    assert captured["session"]["delegation"]["responses"]["tools"][0]["name"] == "ask_farmer_assistant"
