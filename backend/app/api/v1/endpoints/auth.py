from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_auth_context
from app.core.config import settings
from app.db.session import get_db_session
from app.schemas.auth import (
    AuthResponse,
    CurrentAccountResponse,
    LoginRequest,
    RegisterRequest,
)
from app.services import auth as auth_service
from app.services.auth import AuthContext, AuthServiceError

router = APIRouter(prefix="/auth", tags=["authentication"])


def _set_refresh_cookie(response: Response, refresh_token: str) -> None:
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=refresh_token,
        max_age=settings.refresh_token_days * 24 * 60 * 60,
        httponly=True,
        secure=settings.app_env.lower() == "production",
        samesite="lax",
        path=f"{settings.api_v1_prefix}/auth",
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key=settings.refresh_cookie_name,
        httponly=True,
        secure=settings.app_env.lower() == "production",
        samesite="lax",
        path=f"{settings.api_v1_prefix}/auth",
    )


def _check_request_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin and origin.rstrip("/") not in settings.allowed_frontend_origins:
        raise HTTPException(status_code=403, detail="Request origin is not allowed")


def _raise_auth_error(error: AuthServiceError) -> None:
    raise HTTPException(status_code=error.status_code, detail=error.detail) from error


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> AuthResponse:
    _check_request_origin(request)
    try:
        issued = await auth_service.register(
            session, payload, user_agent=request.headers.get("user-agent")
        )
    except AuthServiceError as error:
        _raise_auth_error(error)
    _set_refresh_cookie(response, issued.refresh_token)
    return issued.response


@router.post("/login", response_model=AuthResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> AuthResponse:
    _check_request_origin(request)
    try:
        issued = await auth_service.login(
            session, payload, user_agent=request.headers.get("user-agent")
        )
    except AuthServiceError as error:
        _raise_auth_error(error)
    _set_refresh_cookie(response, issued.refresh_token)
    return issued.response


@router.post("/refresh", response_model=AuthResponse)
async def refresh(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> AuthResponse:
    _check_request_origin(request)
    try:
        issued = await auth_service.refresh(
            session,
            request.cookies.get(settings.refresh_cookie_name),
            user_agent=request.headers.get("user-agent"),
        )
    except AuthServiceError as error:
        _clear_refresh_cookie(response)
        _raise_auth_error(error)
    _set_refresh_cookie(response, issued.refresh_token)
    return issued.response


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    _check_request_origin(request)
    await auth_service.logout(session, request.cookies.get(settings.refresh_cookie_name))
    _clear_refresh_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=CurrentAccountResponse)
async def current_account(
    context: AuthContext = Depends(get_auth_context),
    session: AsyncSession = Depends(get_db_session),
) -> CurrentAccountResponse:
    try:
        return await auth_service.current_account(session, context)
    except AuthServiceError as error:
        _raise_auth_error(error)
