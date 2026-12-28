import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_auth_context
from app.db.session import get_db_session
from app.schemas.farm import FarmCreate, FarmResponse
from app.services.auth import AuthContext
from app.services.farms import create_farm, get_farm, list_farms

router = APIRouter(prefix="/farms", tags=["farms"])


@router.get("", response_model=list[FarmResponse])
async def get_farms(
    context: AuthContext = Depends(get_auth_context),
    session: AsyncSession = Depends(get_db_session),
) -> list[FarmResponse]:
    return await list_farms(session, context)


@router.post("", response_model=FarmResponse, status_code=status.HTTP_201_CREATED)
async def post_farm(
    payload: FarmCreate,
    context: AuthContext = Depends(get_auth_context),
    session: AsyncSession = Depends(get_db_session),
) -> FarmResponse:
    return await create_farm(session, context, payload)


@router.get("/{farm_id}", response_model=FarmResponse)
async def get_one_farm(
    farm_id: uuid.UUID,
    context: AuthContext = Depends(get_auth_context),
    session: AsyncSession = Depends(get_db_session),
) -> FarmResponse:
    try:
        return await get_farm(session, context, farm_id)
    except LookupError:
        raise HTTPException(status_code=404, detail="Farm not found") from None
