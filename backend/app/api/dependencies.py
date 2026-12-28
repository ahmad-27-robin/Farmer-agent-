import uuid
from datetime import UTC, datetime

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_access_token
from app.db.session import get_db_session
from app.repositories.auth import AuthRepository
from app.services.auth import AuthContext

bearer_scheme = HTTPBearer(auto_error=False)


async def get_auth_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: AsyncSession = Depends(get_db_session),
) -> AuthContext:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Please sign in to continue",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None:
        raise unauthorized
    try:
        claims = decode_access_token(credentials.credentials)
        if claims.get("typ") != "access":
            raise unauthorized
        user_id = uuid.UUID(claims["sub"])
        tenant_id = uuid.UUID(claims["tenant_id"])
        session_id = uuid.UUID(claims["sid"])
    except (jwt.PyJWTError, KeyError, TypeError, ValueError):
        raise unauthorized from None

    principal = await AuthRepository(session).get_active_principal(
        user_id=user_id,
        tenant_id=tenant_id,
        session_id=session_id,
    )
    if not principal or principal[4].expires_at <= datetime.now(UTC):
        raise unauthorized

    membership = principal[3]
    return AuthContext(
        user_id=user_id,
        tenant_id=tenant_id,
        session_id=session_id,
        role=membership.role,
    )
