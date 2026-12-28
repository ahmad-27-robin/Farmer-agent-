import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import (
    create_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
    verify_unknown_user_password,
)
from app.models.auth import Tenant, TenantMembership, User, UserProfile, UserSession
from app.repositories.auth import AuthRepository
from app.schemas.auth import (
    AuthResponse,
    CurrentAccountResponse,
    LoginRequest,
    RegisterRequest,
    TenantSummary,
    UserSummary,
)


class AuthServiceError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


@dataclass(frozen=True)
class IssuedTokens:
    response: AuthResponse
    refresh_token: str


@dataclass(frozen=True)
class AuthContext:
    user_id: uuid.UUID
    tenant_id: uuid.UUID
    session_id: uuid.UUID
    role: str


def _auth_response(
    *,
    user: User,
    profile: UserProfile | None,
    tenant: Tenant,
    membership: TenantMembership,
    session_id: uuid.UUID,
) -> AuthResponse:
    access_token = create_access_token(
        user_id=user.id, tenant_id=tenant.id, session_id=session_id
    )
    return AuthResponse(
        access_token=access_token,
        expires_in=settings.access_token_minutes * 60,
        user=UserSummary(
            id=user.id,
            email=user.email,
            display_name=profile.display_name if profile else None,
            preferred_language=profile.preferred_language if profile else "en",
            preferred_units=profile.preferred_units if profile else "local",
        ),
        tenant=TenantSummary(id=tenant.id, name=tenant.name, role=membership.role),
    )


async def _new_session(
    session: AsyncSession,
    *,
    user: User,
    tenant: Tenant,
    membership: TenantMembership,
    profile: UserProfile | None,
    user_agent: str | None,
    family_id: uuid.UUID | None = None,
) -> IssuedTokens:
    raw_refresh_token = new_refresh_token()
    now = datetime.now(UTC)
    refresh_session = UserSession(
        tenant_id=tenant.id,
        user_id=user.id,
        token_hash=hash_refresh_token(raw_refresh_token),
        family_id=family_id or uuid.uuid4(),
        expires_at=now + timedelta(days=settings.refresh_token_days),
        user_agent=user_agent[:500] if user_agent else None,
    )
    session.add(refresh_session)
    await session.flush()
    return IssuedTokens(
        response=_auth_response(
            user=user,
            profile=profile,
            tenant=tenant,
            membership=membership,
            session_id=refresh_session.id,
        ),
        refresh_token=raw_refresh_token,
    )


async def register(
    session: AsyncSession, payload: RegisterRequest, *, user_agent: str | None
) -> IssuedTokens:
    repository = AuthRepository(session)
    email = str(payload.email).strip()
    normalized_email = email.lower()
    if await repository.get_user_by_normalized_email(normalized_email):
        raise AuthServiceError(409, "An account with this email already exists")

    user = User(
        email=email,
        email_normalized=normalized_email,
        password_hash=hash_password(payload.password),
    )
    tenant = Tenant(name=payload.tenant_name)
    session.add_all([user, tenant])
    try:
        await session.flush()
        membership = TenantMembership(tenant_id=tenant.id, user_id=user.id, role="owner")
        profile = UserProfile(
            user_id=user.id,
            display_name=payload.display_name,
            preferred_language=payload.preferred_language,
            preferred_units=payload.preferred_units,
        )
        session.add_all([membership, profile])
        await session.flush()
        issued = await _new_session(
            session,
            user=user,
            tenant=tenant,
            membership=membership,
            profile=profile,
            user_agent=user_agent,
        )
        await session.commit()
        return issued
    except IntegrityError as exc:
        await session.rollback()
        raise AuthServiceError(409, "An account with this email already exists") from exc


async def login(
    session: AsyncSession, payload: LoginRequest, *, user_agent: str | None
) -> IssuedTokens:
    repository = AuthRepository(session)
    user = await repository.get_user_by_normalized_email(str(payload.email).strip().lower())
    if user:
        password_valid = verify_password(payload.password, user.password_hash)
    else:
        verify_unknown_user_password(payload.password)
        password_valid = False
    if not user or not user.is_active or not password_valid:
        raise AuthServiceError(401, "Email or password is incorrect")

    membership_and_tenant = await repository.get_user_membership(user.id)
    if not membership_and_tenant:
        raise AuthServiceError(401, "Email or password is incorrect")
    membership, tenant = membership_and_tenant
    profile_result = await session.get(UserProfile, user.id)
    user.last_login_at = datetime.now(UTC)
    try:
        issued = await _new_session(
            session,
            user=user,
            tenant=tenant,
            membership=membership,
            profile=profile_result,
            user_agent=user_agent,
        )
        await session.commit()
        return issued
    except Exception:
        await session.rollback()
        raise


async def refresh(
    session: AsyncSession, raw_refresh_token: str | None, *, user_agent: str | None
) -> IssuedTokens:
    if not raw_refresh_token:
        raise AuthServiceError(401, "Refresh session is missing or expired")

    repository = AuthRepository(session)
    old_session = await repository.get_refresh_session(
        hash_refresh_token(raw_refresh_token), lock=True
    )
    now = datetime.now(UTC)
    if not old_session:
        await session.rollback()
        raise AuthServiceError(401, "Refresh session is missing or expired")
    if old_session.revoked_at is not None:
        await repository.revoke_session_family(old_session.family_id)
        await session.commit()
        raise AuthServiceError(401, "Refresh token reuse detected; please sign in again")
    if old_session.expires_at <= now:
        old_session.revoked_at = now
        await session.commit()
        raise AuthServiceError(401, "Refresh session is missing or expired")

    principal = await repository.get_active_principal(
        user_id=old_session.user_id,
        tenant_id=old_session.tenant_id,
        session_id=old_session.id,
    )
    if not principal:
        old_session.revoked_at = now
        await session.commit()
        raise AuthServiceError(401, "Refresh session is no longer active")

    user, profile, tenant, membership, _ = principal
    old_session.revoked_at = now
    old_session.last_used_at = now
    try:
        issued = await _new_session(
            session,
            user=user,
            tenant=tenant,
            membership=membership,
            profile=profile,
            user_agent=user_agent,
            family_id=old_session.family_id,
        )
        await session.commit()
        return issued
    except Exception:
        await session.rollback()
        raise


async def logout(session: AsyncSession, raw_refresh_token: str | None) -> None:
    if not raw_refresh_token:
        return
    repository = AuthRepository(session)
    refresh_session = await repository.get_refresh_session(hash_refresh_token(raw_refresh_token))
    if refresh_session and refresh_session.revoked_at is None:
        refresh_session.revoked_at = datetime.now(UTC)
        await session.commit()


async def current_account(
    session: AsyncSession, context: AuthContext
) -> CurrentAccountResponse:
    result = await AuthRepository(session).get_account_for_tenant(
        user_id=context.user_id, tenant_id=context.tenant_id
    )
    if not result:
        raise AuthServiceError(401, "Account is no longer active")
    user, profile, tenant, membership = result
    return CurrentAccountResponse(
        user=UserSummary(
            id=user.id,
            email=user.email,
            display_name=profile.display_name if profile else None,
            preferred_language=profile.preferred_language if profile else "en",
            preferred_units=profile.preferred_units if profile else "local",
        ),
        tenant=TenantSummary(id=tenant.id, name=tenant.name, role=membership.role),
    )
