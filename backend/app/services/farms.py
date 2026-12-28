import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.farm import Farm
from app.repositories.farms import FarmRepository
from app.schemas.farm import FarmCreate, FarmResponse
from app.services.auth import AuthContext


async def list_farms(session: AsyncSession, context: AuthContext) -> list[FarmResponse]:
    farms = await FarmRepository(session).list_for_tenant(context.tenant_id)
    return [FarmResponse.model_validate(farm) for farm in farms]


async def get_farm(
    session: AsyncSession, context: AuthContext, farm_id: uuid.UUID
) -> FarmResponse:
    farm = await FarmRepository(session).get_for_tenant(context.tenant_id, farm_id)
    if not farm:
        raise LookupError("Farm not found")
    return FarmResponse.model_validate(farm)


async def create_farm(
    session: AsyncSession, context: AuthContext, payload: FarmCreate
) -> FarmResponse:
    farm = Farm(
        tenant_id=context.tenant_id,
        created_by_user_id=context.user_id,
        name=payload.name.strip(),
        location_label=payload.location_label.strip() if payload.location_label else None,
        latitude=payload.latitude,
        longitude=payload.longitude,
    )
    session.add(farm)
    await session.commit()
    await session.refresh(farm)
    return FarmResponse.model_validate(farm)
