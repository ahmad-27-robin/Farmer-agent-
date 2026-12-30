from __future__ import annotations

import json
import uuid

import pytest
from httpx import AsyncClient

from app.agent.memory_tools import CompletedLeafDiagnosis
from app.api.v1.endpoints import conversations as conversation_endpoint
from app.integrations import vision_client as vision_client_module
from app.schemas.vision import VisionCandidate, VisionPrediction
from app.services import conversations as conversation_service
from app.services.document_storage import document_storage
from app.services.memory import memory_file_store

PNG_BYTES = b"\x89PNG\r\n\x1a\nmock leaf image bytes"


async def _account_and_conversation(
    client: AsyncClient,
    created_accounts: dict[str, list[uuid.UUID]],
    *,
    prefix: str,
) -> tuple[dict[str, str], str]:
    registered = await client.post(
        "/api/v1/auth/register",
        json={
            "email": f"{prefix}-{uuid.uuid4().hex}@example.com",
            "password": "correct horse battery staple 2026",
            "display_name": "Vision Test Farmer",
            "tenant_name": f"Vision Workspace {uuid.uuid4().hex[:8]}",
            "preferred_language": "en",
            "preferred_units": "local",
        },
    )
    assert registered.status_code == 201, registered.text
    created_accounts["users"].append(uuid.UUID(registered.json()["user"]["id"]))
    created_accounts["tenants"].append(uuid.UUID(registered.json()["tenant"]["id"]))
    headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}
    conversation = await client.post("/api/v1/conversations", headers=headers)
    assert conversation.status_code == 201, conversation.text
    return headers, conversation.json()["id"]


def _prediction() -> VisionPrediction:
    return VisionPrediction(
        status="screened",
        crop_label="Apple",
        crop_confidence=0.87,
        crop_candidates=[VisionCandidate(label="Apple", score=0.87)],
        condition_candidates=[VisionCandidate(label="Apple scab", score=0.68)],
        crop_detector="original",
        crop_model_used="Apple",
        model_repository="ixrbhii/multicrop-disease-models",
        model_revision="ac1536cdd3290ba5ab3b6d9c8149638500434e52",
        message="Visual screening candidates only.",
        inference_ms=125,
    )


@pytest.mark.asyncio
async def test_photo_chat_stream_persists_attachments_diagnosis_and_history(
    client: AsyncClient,
    created_accounts: dict[str, list[uuid.UUID]],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    headers, conversation_id = await _account_and_conversation(
        client, created_accounts, prefix="vision-chat"
    )
    monkeypatch.setattr(memory_file_store, "root", tmp_path / "memory")
    monkeypatch.setattr(document_storage, "root", tmp_path / "uploads")
    monkeypatch.setattr(conversation_service, "ensure_agent_configured", lambda: None)
    monkeypatch.setattr(conversation_endpoint, "ensure_agent_configured", lambda: None)

    async def fake_agent(*, input_text, snapshot, language, context):
        assert "(No text; the farmer attached a leaf photo.)" in input_text
        assert "diagnose_leaf attachment_number=1" in input_text
        assert len(context.image_attachments) == 1
        image = context.image_attachments[0]
        await context.progress_sink(
            {"type": "vision_started", "attachment_id": str(image.document_id), "filename": image.filename}
        )
        prediction = _prediction()
        context.vision_diagnoses.append(CompletedLeafDiagnosis(image=image, prediction=prediction))
        await context.progress_sink(
            {
                "type": "vision_result",
                "diagnosis": {
                    **prediction.model_dump(mode="json"),
                    "attachment_id": str(image.document_id),
                    "filename": image.filename,
                },
            }
        )
        return "The image screening estimate is Apple; this is not a confirmed diagnosis."

    monkeypatch.setattr(conversation_service, "run_farmer_agent", fake_agent)
    upload = await client.post(
        f"/api/v1/conversations/{conversation_id}/images",
        headers=headers,
        files={"file": ("leaf.png", PNG_BYTES, "image/png")},
    )
    assert upload.status_code == 201, upload.text
    image_id = upload.json()["id"]

    streamed = await client.post(
        f"/api/v1/conversations/{conversation_id}/messages/stream",
        headers=headers,
        json={"content": "", "language": "en", "attachment_ids": [image_id]},
    )
    assert streamed.status_code == 200, streamed.text
    events = [
        json.loads(block.removeprefix("data: "))
        for block in streamed.text.strip().split("\n\n")
        if block.startswith("data: ")
    ]
    assert [event["type"] for event in events] == ["vision_started", "vision_result", "final"]
    turn = events[-1]["turn"]
    assert turn["user_message"]["content"] == ""
    assert turn["user_message"]["attachments"][0]["id"] == image_id
    diagnosis = turn["assistant_message"]["image_diagnoses"][0]
    assert diagnosis["crop_label"] == "Apple"
    assert diagnosis["condition_candidates"][0]["label"] == "Apple scab"
    assert diagnosis["model_revision"] == _prediction().model_revision

    history = await client.get(
        f"/api/v1/conversations/{conversation_id}/messages", headers=headers
    )
    assert history.status_code == 200
    assert history.json()[0]["attachments"][0]["id"] == image_id
    assert history.json()[1]["image_diagnoses"][0]["crop_confidence"] == pytest.approx(0.87)


@pytest.mark.asyncio
async def test_attachment_ids_must_be_owned_images_in_the_current_conversation(
    client: AsyncClient,
    created_accounts: dict[str, list[uuid.UUID]],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    headers, first_conversation = await _account_and_conversation(
        client, created_accounts, prefix="vision-scope"
    )
    monkeypatch.setattr(document_storage, "root", tmp_path / "uploads")
    monkeypatch.setattr(conversation_service, "ensure_agent_configured", lambda: None)
    first_upload = await client.post(
        f"/api/v1/conversations/{first_conversation}/images",
        headers=headers,
        files={"file": ("first.png", PNG_BYTES, "image/png")},
    )
    assert first_upload.status_code == 201
    second_conversation = await client.post("/api/v1/conversations", headers=headers)
    assert second_conversation.status_code == 201
    second_id = second_conversation.json()["id"]

    rejected = await client.post(
        f"/api/v1/conversations/{second_id}/messages",
        headers=headers,
        json={"content": "", "attachment_ids": [first_upload.json()["id"]]},
    )
    assert rejected.status_code == 404

    other_headers, other_conversation = await _account_and_conversation(
        client, created_accounts, prefix="vision-other-tenant"
    )
    cross_tenant = await client.post(
        f"/api/v1/conversations/{other_conversation}/messages",
        headers=other_headers,
        json={"content": "", "attachment_ids": [first_upload.json()["id"]]},
    )
    assert cross_tenant.status_code == 404


@pytest.mark.asyncio
async def test_deleting_photo_cascades_attachment_and_diagnosis_and_removes_file(
    client: AsyncClient,
    created_accounts: dict[str, list[uuid.UUID]],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    headers, conversation_id = await _account_and_conversation(
        client, created_accounts, prefix="vision-delete"
    )
    monkeypatch.setattr(memory_file_store, "root", tmp_path / "memory")
    monkeypatch.setattr(document_storage, "root", tmp_path / "uploads")
    monkeypatch.setattr(conversation_service, "ensure_agent_configured", lambda: None)

    async def fake_agent(*, input_text, snapshot, language, context):
        context.vision_diagnoses.append(
            CompletedLeafDiagnosis(image=context.image_attachments[0], prediction=_prediction())
        )
        return "Screening saved."

    monkeypatch.setattr(conversation_service, "run_farmer_agent", fake_agent)
    upload = await client.post(
        f"/api/v1/conversations/{conversation_id}/images",
        headers=headers,
        files={"file": ("leaf.png", PNG_BYTES, "image/png")},
    )
    image_id = upload.json()["id"]
    await client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        headers=headers,
        json={"content": "screen this", "attachment_ids": [image_id]},
    )
    path = document_storage._path(f"{created_accounts['tenants'][-1]}/{image_id}/{image_id}.png")
    assert path.exists()

    deleted = await client.delete(f"/api/v1/documents/{image_id}", headers=headers)
    assert deleted.status_code == 204
    assert not path.exists()
    history = await client.get(
        f"/api/v1/conversations/{conversation_id}/messages", headers=headers
    )
    assert history.json()[0]["attachments"] == []
    assert history.json()[1]["image_diagnoses"] == []


@pytest.mark.asyncio
async def test_vision_service_client_reports_service_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeResponse:
        def __init__(self, status_code: int) -> None:
            self.status_code = status_code

        def raise_for_status(self) -> None:
            if self.status_code >= 400:
                import httpx

                request = httpx.Request("POST", "http://vision/predict")
                response = httpx.Response(self.status_code, request=request)
                raise httpx.HTTPStatusError("failure", request=request, response=response)

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args) -> None:
            return None

        async def post(self, *args, **kwargs):
            return FakeResponse(503)

    monkeypatch.setattr(vision_client_module.httpx, "AsyncClient", FakeAsyncClient)
    with pytest.raises(vision_client_module.VisionServiceError, match="unavailable"):
        await vision_client_module.VisionServiceClient().predict(
            filename="leaf.png", content_type="image/png", image_bytes=PNG_BYTES
        )
