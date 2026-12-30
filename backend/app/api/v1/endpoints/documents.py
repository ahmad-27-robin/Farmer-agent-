import uuid
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_auth_context
from app.core.config import settings
from app.db.session import get_db_session
from app.schemas.documents import DocumentResponse
from app.services.auth import AuthContext
from app.services.documents import (
    DocumentServiceError,
    delete_document,
    get_document,
    list_library_documents,
    read_document_file,
    retry_document,
    upload_document,
)

router = APIRouter(prefix="/documents", tags=["documents"])


def _raise_document_error(error: DocumentServiceError) -> None:
    raise HTTPException(status_code=error.status_code, detail=error.detail) from error


@router.post("", response_model=DocumentResponse, status_code=status.HTTP_202_ACCEPTED)
async def post_document(
    file: UploadFile = File(...),
    scope: Literal["library", "conversation"] = Form("library"),
    conversation_id: uuid.UUID | None = Form(None),
    context: AuthContext = Depends(get_auth_context),
    session: AsyncSession = Depends(get_db_session),
) -> DocumentResponse:
    content = await file.read(settings.max_document_upload_bytes + 1)
    try:
        return await upload_document(
            session,
            context,
            filename=file.filename or "",
            content=content,
            scope=scope,
            conversation_id=conversation_id,
        )
    except DocumentServiceError as error:
        _raise_document_error(error)


@router.get("", response_model=list[DocumentResponse])
async def get_documents(
    context: AuthContext = Depends(get_auth_context),
    session: AsyncSession = Depends(get_db_session),
) -> list[DocumentResponse]:
    return await list_library_documents(session, context)


@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document_status(
    document_id: uuid.UUID,
    context: AuthContext = Depends(get_auth_context),
    session: AsyncSession = Depends(get_db_session),
) -> DocumentResponse:
    try:
        document = await get_document(session, context, document_id)
        return DocumentResponse.model_validate(document)
    except DocumentServiceError as error:
        _raise_document_error(error)


@router.get("/{document_id}/file")
async def get_document_file(
    document_id: uuid.UUID,
    context: AuthContext = Depends(get_auth_context),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    try:
        document, content = await read_document_file(session, context, document_id)
    except DocumentServiceError as error:
        _raise_document_error(error)
    filename = quote(document.filename, safe="")
    return Response(
        content=content,
        media_type=document.content_type,
        headers={
            "Content-Disposition": f"inline; filename*=UTF-8''{filename}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.post("/{document_id}/retry", response_model=DocumentResponse, status_code=202)
async def retry_document_processing(
    document_id: uuid.UUID,
    context: AuthContext = Depends(get_auth_context),
    session: AsyncSession = Depends(get_db_session),
) -> DocumentResponse:
    try:
        return await retry_document(session, context, document_id)
    except DocumentServiceError as error:
        _raise_document_error(error)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_document(
    document_id: uuid.UUID,
    context: AuthContext = Depends(get_auth_context),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    try:
        await delete_document(session, context, document_id)
    except DocumentServiceError as error:
        _raise_document_error(error)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
