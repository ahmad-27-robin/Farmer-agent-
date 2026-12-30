import json
import uuid

import pytest
from httpx import AsyncClient

from app.agent.memory_tools import WebCitation
from app.api.v1.endpoints import conversations as conversation_endpoint
from app.services import conversations as conversation_service
from app.services.memory import memory_file_store
from app.services.memory_store import MemoryEditRequest, MemoryOperation
from app.services.past_conversations import search_past_conversations


@pytest.mark.asyncio
async def test_chat_history_is_saved_and_searchable_with_memory_files(
    client: AsyncClient,
    created_accounts: dict[str, list[uuid.UUID]],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    email = f"chat-{uuid.uuid4().hex}@example.com"
    registered = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "correct horse battery staple 2026",
            "display_name": "Chat Test Farmer",
            "tenant_name": "Chat Test Workspace",
            "preferred_language": "en",
            "preferred_units": "local",
        },
    )
    assert registered.status_code == 201, registered.text
    user_id = uuid.UUID(registered.json()["user"]["id"])
    tenant_id = uuid.UUID(registered.json()["tenant"]["id"])
    created_accounts["users"].append(user_id)
    created_accounts["tenants"].append(tenant_id)
    token = registered.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    monkeypatch.setattr(memory_file_store, "root", tmp_path)
    await memory_file_store.edit(
        tenant_id,
        user_id,
        MemoryEditRequest(
            target="memory",
            operations=[
                MemoryOperation(
                    action="add",
                    content="The farmer says they applied fertilizer X to the wheat plot last week",
                )
            ],
        ),
    )
    memory_response = await client.get("/api/v1/memory", headers=headers)
    assert memory_response.status_code == 200
    assert memory_response.json()["workspace"]["character_limit"] == 2_200
    assert memory_response.json()["user"]["character_limit"] == 1_375

    observed_snapshots = []
    review_calls = []

    async def fake_agent(*, input_text, snapshot, language, context):
        observed_snapshots.append(snapshot)
        return "I have your farm context. What would you like to know?"

    async def fake_review(tenant_id, user_id, conversation_id):
        review_calls.append((tenant_id, user_id, conversation_id))

    monkeypatch.setattr(conversation_service, "ensure_agent_configured", lambda: None)
    monkeypatch.setattr(conversation_service, "run_farmer_agent", fake_agent)
    from app.api.v1.endpoints import conversations as conversation_endpoint

    monkeypatch.setattr(conversation_endpoint, "review_conversation_memory", fake_review)

    first_conversation = await client.post("/api/v1/conversations", headers=headers)
    assert first_conversation.status_code == 201, first_conversation.text
    first_id = first_conversation.json()["id"]
    first_turn = await client.post(
        f"/api/v1/conversations/{first_id}/messages",
        headers=headers,
        json={"content": "What fertilizer did I say I used?", "language": "en"},
    )
    assert first_turn.status_code == 200, first_turn.text
    assert first_turn.json()["user_message"]["content"] == "What fertilizer did I say I used?"
    assert "I have your farm context" in first_turn.json()["assistant_message"]["content"]
    assert first_turn.json()["memory_review_scheduled"] is False
    assert "applied fertilizer X" in observed_snapshots[0].workspace_memory.content

    cleared = await client.delete("/api/v1/memory/memory", headers=headers)
    assert cleared.status_code == 200
    assert cleared.json()["content"] == ""

    for turn_number in range(2, 5):
        next_turn = await client.post(
            f"/api/v1/conversations/{first_id}/messages",
            headers=headers,
            json={"content": f"Follow-up number {turn_number}", "language": "en"},
        )
        assert next_turn.status_code == 200, next_turn.text
        assert next_turn.json()["memory_review_scheduled"] is (turn_number == 4)
    assert len(review_calls) == 1

    persisted = await client.get(
        f"/api/v1/conversations/{first_id}/messages", headers=headers
    )
    assert [item["role"] for item in persisted.json()] == ["user", "assistant"] * 4

    second_conversation = await client.post("/api/v1/conversations", headers=headers)
    second_id = second_conversation.json()["id"]
    await client.post(
        f"/api/v1/conversations/{second_id}/messages",
        headers=headers,
        json={"content": "Find my earlier fertilizer conversation", "language": "en"},
    )
    assert "applied fertilizer X" not in observed_snapshots[4].workspace_memory.content
    history = await search_past_conversations(
        tenant_id=tenant_id,
        user_id=user_id,
        current_conversation_id=uuid.UUID(second_id),
        query="fertilizer",
    )
    assert history
    assert history[0]["conversation_id"] == first_id

    other_user = await client.post(
        "/api/v1/auth/register",
        json={
            "email": f"other-{uuid.uuid4().hex}@example.com",
            "password": "correct horse battery staple 2026",
            "display_name": "Other Farmer",
            "tenant_name": "Other Workspace",
            "preferred_language": "en",
            "preferred_units": "local",
        },
    )
    assert other_user.status_code == 201
    created_accounts["users"].append(uuid.UUID(other_user.json()["user"]["id"]))
    created_accounts["tenants"].append(uuid.UUID(other_user.json()["tenant"]["id"]))
    cross_tenant = await client.get(
        f"/api/v1/conversations/{first_id}/messages",
        headers={"Authorization": f"Bearer {other_user.json()['access_token']}"},
    )
    assert cross_tenant.status_code == 404


@pytest.mark.asyncio
async def test_stream_shows_research_context_and_saves_citations(
    client: AsyncClient,
    created_accounts: dict[str, list[uuid.UUID]],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    registered = await client.post(
        "/api/v1/auth/register",
        json={
            "email": f"sources-{uuid.uuid4().hex}@example.com",
            "password": "correct horse battery staple 2026",
            "display_name": "Source Test Farmer",
            "tenant_name": "Source Test Workspace",
            "preferred_language": "en",
            "preferred_units": "local",
        },
    )
    assert registered.status_code == 201, registered.text
    user_id = uuid.UUID(registered.json()["user"]["id"])
    tenant_id = uuid.UUID(registered.json()["tenant"]["id"])
    created_accounts["users"].append(user_id)
    created_accounts["tenants"].append(tenant_id)
    headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}
    monkeypatch.setattr(memory_file_store, "root", tmp_path)

    async def fake_agent(*, input_text, snapshot, language, context):
        await context.progress_sink({"type": "search_started", "query": "current crop guidance"})
        await context.progress_sink(
            {
                "type": "source_context",
                "source": {
                    "citation_id": "S1",
                    "title": "Agriculture department guide",
                    "url": "https://agriculture.example.gov/guidance",
                    "excerpt": "Use the product label and local agricultural guidance.",
                    "retrieved_at": "2026-12-28T10:00:00+00:00",
                    "published_date": "2026-10-01",
                    "provider": "tavily",
                },
            }
        )
        context.sources.append(
            WebCitation(
                citation_id="S1",
                title="Agriculture department guide",
                url="https://agriculture.example.gov/guidance",
                excerpt="Use the product label and local agricultural guidance.",
                retrieved_at="2026-12-28T10:00:00+00:00",
                published_date="2026-10-01",
            )
        )
        return "The guidance says to follow the label [S1]."

    monkeypatch.setattr(conversation_service, "ensure_agent_configured", lambda: None)
    monkeypatch.setattr(conversation_service, "run_farmer_agent", fake_agent)
    monkeypatch.setattr(conversation_endpoint, "ensure_agent_configured", lambda: None)
    async def skip_review(*_args):
        return None
    monkeypatch.setattr(conversation_endpoint, "review_conversation_memory", skip_review)

    conversation = await client.post("/api/v1/conversations", headers=headers)
    conversation_id = conversation.json()["id"]
    streamed = await client.post(
        f"/api/v1/conversations/{conversation_id}/messages/stream",
        headers=headers,
        json={"content": "Look up current crop guidance", "language": "en"},
    )
    assert streamed.status_code == 200
    events = [
        json.loads(block.removeprefix("data: "))
        for block in streamed.text.strip().split("\n\n")
        if block.startswith("data: ")
    ]
    assert [item["type"] for item in events] == ["search_started", "source_context", "final"]
    final_turn = events[-1]["turn"]
    assert "[S1]" in final_turn["assistant_message"]["content"]
    assert final_turn["assistant_message"]["sources"][0]["url"] == "https://agriculture.example.gov/guidance"

    persisted = await client.get(
        f"/api/v1/conversations/{conversation_id}/messages", headers=headers
    )
    assert persisted.json()[-1]["sources"][0]["citation_id"] == "S1"
