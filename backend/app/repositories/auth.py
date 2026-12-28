import uuid
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.auth import Tenant, TenantMembership, User, UserProfile, UserSession


class AuthRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_user_by_normalized_email(self, email: str) -> User | None:
        result = await self.session.execute(
            select(User).where(User.email_normalized == email)
        )
        return result.scalar_one_or_none()

    async def get_user_membership(self, user_id: uuid.UUID) -> tuple[TenantMembership, Tenant] | None:
        result = await self.session.execute(
            select(TenantMembership, Tenant)
            .join(Tenant, Tenant.id == TenantMembership.tenant_id)
            .where(TenantMembership.user_id == user_id, Tenant.is_active.is_(True))
            .order_by(TenantMembership.created_at)
            .limit(1)
        )
        row = result.one_or_none()
        return (row[0], row[1]) if row else None

    async def get_refresh_session(self, token_hash: str, *, lock: bool = False) -> UserSession | None:
        statement = select(UserSession).where(UserSession.token_hash == token_hash)
        if lock:
            statement = statement.with_for_update()
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def revoke_session_family(self, family_id: uuid.UUID) -> None:
        await self.session.execute(
            update(UserSession)
            .where(UserSession.family_id == family_id, UserSession.revoked_at.is_(None))
            .values(revoked_at=datetime.now(UTC))
        )

    async def get_active_principal(
        self,
        *,
        user_id: uuid.UUID,
        tenant_id: uuid.UUID,
        session_id: uuid.UUID,
    ) -> tuple[User, UserProfile | None, Tenant, TenantMembership, UserSession] | None:
        result = await self.session.execute(
            select(User, UserProfile, Tenant, TenantMembership, UserSession)
            .join(TenantMembership, TenantMembership.user_id == User.id)
            .join(Tenant, Tenant.id == TenantMembership.tenant_id)
            .join(
                UserSession,
                (UserSession.user_id == User.id)
                & (UserSession.tenant_id == Tenant.id),
            )
            .outerjoin(UserProfile, UserProfile.user_id == User.id)
            .where(
                User.id == user_id,
                User.is_active.is_(True),
                Tenant.id == tenant_id,
                Tenant.is_active.is_(True),
                UserSession.id == session_id,
                UserSession.revoked_at.is_(None),
            )
        )
        row = result.one_or_none()
        return tuple(row) if row else None

    async def get_account_for_tenant(
        self, *, user_id: uuid.UUID, tenant_id: uuid.UUID
    ) -> tuple[User, UserProfile | None, Tenant, TenantMembership] | None:
        result = await self.session.execute(
            select(User, UserProfile, Tenant, TenantMembership)
            .join(TenantMembership, TenantMembership.user_id == User.id)
            .join(Tenant, Tenant.id == TenantMembership.tenant_id)
            .outerjoin(UserProfile, UserProfile.user_id == User.id)
            .where(
                User.id == user_id,
                User.is_active.is_(True),
                Tenant.id == tenant_id,
                Tenant.is_active.is_(True),
            )
        )
        row = result.one_or_none()
        return tuple(row) if row else None
