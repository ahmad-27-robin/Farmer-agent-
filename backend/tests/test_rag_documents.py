import json
import uuid

import pytest
from agents.tool_context import ToolContext
from httpx import AsyncClient
from sqlalchemy import select

from app.db.session import AsyncSessionFactory
from app.agent.memory_tools import FarmerAgentContext, search_my_documents
from app.models.documents import Document, DocumentChunk
from app.models.jobs import BackgroundJob
from app.services import document_retrieval, document_worker
from app.services.document_processing import extract_document_pages, split_document_pages
from app.services.document_storage import document_storage
from app.services.memory import memory_file_store


@pytest.mark.asyncio
async def test_library_upload_is_processed_cited_and_tenant_filtered(
    client: AsyncClient,
    created_accounts: dict[str, list[uuid.UUID]],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    registration = await client.post(
        "/api/v1/auth/register",
        json={
            "email": f"rag-{uuid.uuid4().hex}@example.com",
            "password": "correct horse battery staple 2026",
            "display_name": "Document Test Farmer",
            "tenant_name": "Document Test Workspace",
            "preferred_language": "en",
            "preferred_units": "local",
        },
    )
    assert registration.status_code == 201, registration.text
    user_id = uuid.UUID(registration.json()["user"]["id"])
    tenant_id = uuid.UUID(registration.json()["tenant"]["id"])
    created_accounts["users"].append(user_id)
    created_accounts["tenants"].append(tenant_id)
    headers = {"Authorization": f"Bearer {registration.json()['access_token']}"}

    monkeypatch.setattr(document_storage, "root", tmp_path / "uploads")
    monkeypatch.setattr(memory_file_store, "root", tmp_path / "memory")
    report = (
        "Soil report for North field. The soil pH is 6.2. The report recommends testing "
        "organic matter before making fertilizer decisions. This report was prepared for "
        "the 2026 spring season by the regional agriculture laboratory."
    )
    upload = await client.post(
        "/api/v1/documents",
        headers=headers,
        files={"file": ("soil-report.txt", report.encode(), "text/plain")},
        data={"scope": "library"},
    )
    assert upload.status_code == 202, upload.text
    document_id = uuid.UUID(upload.json()["id"])
    assert upload.json()["processing_status"] == "uploaded"

    duplicate = await client.post(
        "/api/v1/documents",
        headers=headers,
        files={"file": ("another-name.txt", report.encode(), "text/plain")},
        data={"scope": "library"},
    )
    assert duplicate.status_code == 409

    async with AsyncSessionFactory() as session:
        job = await session.scalar(
            select(BackgroundJob).where(
                BackgroundJob.tenant_id == tenant_id,
                BackgroundJob.document_id == document_id,
                BackgroundJob.job_type == "document_ingest",
            )
        )
        assert job is not None
        job_id = job.id

    async def local_embed(_chunks):
        return [[1.0] + [0.0] * 1535 for _ in _chunks]

    async def local_extract_and_embed(storage_key: str, filename: str):
        content = await document_storage.read(storage_key)
        chunks = split_document_pages(extract_document_pages(content, filename))
        vectors = await local_embed(chunks)
        return chunks, vectors

    monkeypatch.setattr(document_worker, "extract_and_embed", local_extract_and_embed)
    await document_worker.process_document_job(job_id, tenant_id, document_id, attempt_count=1)

    status = await client.get(f"/api/v1/documents/{document_id}", headers=headers)
    assert status.status_code == 200
    assert status.json()["processing_status"] == "ready"
    async with AsyncSessionFactory() as session:
        stored_chunks = await session.scalars(
            select(DocumentChunk).where(
                DocumentChunk.tenant_id == tenant_id,
                DocumentChunk.document_id == document_id,
            )
        )
        assert len(list(stored_chunks.all())) == 1

    monkeypatch.setattr(document_retrieval, "embed_query", local_embed_query)
    evidence = await document_retrieval.retrieve_document_evidence(
        tenant_id=tenant_id,
        conversation_id=uuid.uuid4(),
        query="What is the soil pH?",
    )
    assert evidence
    assert evidence[0].filename == "soil-report.txt"
    assert "6.2" in evidence[0].content

    progress_events = []

    async def capture_event(event):
        progress_events.append(event)

    agent_context = FarmerAgentContext(
        tenant_id=tenant_id,
        user_id=user_id,
        conversation_id=uuid.uuid4(),
        memory_store=memory_file_store,
        progress_sink=capture_event,
    )
    rag_tool_context = ToolContext(
        context=agent_context,
        tool_name="search_my_documents",
        tool_call_id="rag-call",
        tool_arguments="{}",
    )
    tool_result = await search_my_documents.on_invoke_tool(
        rag_tool_context,
        '{"query":"What is the reported soil pH?","max_results":3}',
    )
    parsed_tool_result = json.loads(tool_result)
    assert parsed_tool_result["results"][0]["citation_id"] == "D1"
    assert parsed_tool_result["results"][0]["page_number"] is None
    assert agent_context.sources[0].document_id == document_id
    assert progress_events[0]["type"] == "document_search_started"
    assert progress_events[1]["type"] == "source_context"

    other_registration = await client.post(
        "/api/v1/auth/register",
        json={
            "email": f"other-rag-{uuid.uuid4().hex}@example.com",
            "password": "correct horse battery staple 2026",
            "display_name": "Another Farmer",
            "tenant_name": "Another Workspace",
            "preferred_language": "en",
            "preferred_units": "local",
        },
    )
    assert other_registration.status_code == 201
    other_user_id = uuid.UUID(other_registration.json()["user"]["id"])
    other_tenant_id = uuid.UUID(other_registration.json()["tenant"]["id"])
    created_accounts["users"].append(other_user_id)
    created_accounts["tenants"].append(other_tenant_id)
    other_evidence = await document_retrieval.retrieve_document_evidence(
        tenant_id=other_tenant_id,
        conversation_id=uuid.uuid4(),
        query="soil pH",
    )
    assert other_evidence == []

    removed = await client.delete(f"/api/v1/documents/{document_id}", headers=headers)
    assert removed.status_code == 204
    assert (await client.get("/api/v1/documents", headers=headers)).json() == []


async def local_embed_query(_query: str) -> list[float]:
    return [1.0] + [0.0] * 1535
