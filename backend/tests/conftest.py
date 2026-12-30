import uuid
from collections.abc import AsyncIterator

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.db.session import AsyncSessionFactory, engine
from app.main import app
from app.models.auth import Tenant, TenantMembership, User
from app.models.farm import Farm
from app.models.messaging import Conversation
from app.models.documents import Document


@pytest_asyncio.fixture
async def client() -> AsyncIterator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as test_client:
        yield test_client


@pytest_asyncio.fixture
async def created_accounts() -> AsyncIterator[dict[str, list[uuid.UUID]]]:
    tracked: dict[str, list[uuid.UUID]] = {"users": [], "tenants": []}
    yield tracked
    async with AsyncSessionFactory() as session:
        if tracked["tenants"]:
            await session.execute(
                delete(Conversation).where(Conversation.tenant_id.in_(tracked["tenants"]))
            )
            await session.execute(delete(Document).where(Document.tenant_id.in_(tracked["tenants"])))
            await session.execute(delete(Farm).where(Farm.tenant_id.in_(tracked["tenants"])))
            await session.execute(
                delete(TenantMembership).where(
                    TenantMembership.tenant_id.in_(tracked["tenants"])
                )
            )
            await session.execute(delete(Tenant).where(Tenant.id.in_(tracked["tenants"])))
        if tracked["users"]:
            await session.execute(delete(User).where(User.id.in_(tracked["users"])))
        await session.commit()
    await engine.dispose()
