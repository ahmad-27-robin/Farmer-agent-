from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from vision_service import app as vision_app_module
from vision_service.errors import ImageInputError


@pytest.mark.asyncio
async def test_prediction_endpoint_requires_internal_bearer_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(vision_app_module, "SERVICE_TOKEN", "test-internal-token")
    monkeypatch.setattr(
        vision_app_module.vision_runtime,
        "predict",
        lambda _content: {"status": "screened"},
    )
    async with AsyncClient(
        transport=ASGITransport(app=vision_app_module.app), base_url="http://vision.test"
    ) as client:
        missing = await client.post(
            "/predict", files={"file": ("leaf.png", b"image", "image/png")}
        )
        wrong = await client.post(
            "/predict",
            headers={"Authorization": "Bearer not-the-token"},
            files={"file": ("leaf.png", b"image", "image/png")},
        )
        authorized = await client.post(
            "/predict",
            headers={"Authorization": "Bearer test-internal-token"},
            files={"file": ("leaf.png", b"image", "image/png")},
        )
    assert missing.status_code == 401
    assert wrong.status_code == 401
    assert authorized.status_code == 200


@pytest.mark.asyncio
async def test_prediction_endpoint_reports_bad_images_and_runtime_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(vision_app_module, "SERVICE_TOKEN", "test-internal-token")
    async with AsyncClient(
        transport=ASGITransport(app=vision_app_module.app), base_url="http://vision.test"
    ) as client:
        bad_mime = await client.post(
            "/predict",
            headers={"Authorization": "Bearer test-internal-token"},
            files={"file": ("leaf.gif", b"GIF89a", "image/gif")},
        )
        monkeypatch.setattr(
            vision_app_module.vision_runtime,
            "predict",
            lambda _content: (_ for _ in ()).throw(ImageInputError("invalid mock image")),
        )
        invalid_image = await client.post(
            "/predict",
            headers={"Authorization": "Bearer test-internal-token"},
            files={"file": ("leaf.png", b"not a decodable PNG", "image/png")},
        )
        monkeypatch.setattr(
            vision_app_module.vision_runtime,
            "predict",
            lambda _content: (_ for _ in ()).throw( RuntimeError("mock model failure")),
        )
        unavailable = await client.post(
            "/predict",
            headers={"Authorization": "Bearer test-internal-token"},
            files={"file": ("leaf.png", b"\x89PNG\r\n\x1a\nmock", "image/png")},
        )
    assert bad_mime.status_code == 415
    assert invalid_image.status_code == 415
    assert unavailable.status_code == 503
