import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.farm import Farm


class FarmRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_for_tenant(self, tenant_id: uuid.UUID) -> list[Farm]:
        result = await self.session.scalars(
            select(Farm)
            .where(Farm.tenant_id == tenant_id)
            .order_by(Farm.created_at.desc())
        )
        return list(result.all())

    async def get_for_tenant(self, tenant_id: uuid.UUID, farm_id: uuid.UUID) -> Farm | None:
        result = await self.session.execute(
            select(Farm).where(Farm.tenant_id == tenant_id, Farm.id == farm_id)
        )
        return result.scalar_one_or_none()
