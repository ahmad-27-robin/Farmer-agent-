import hashlib
import uuid
import zipfile
from io import BytesIO
from pathlib import PurePosixPath

from sqlalchemy import delete, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.documents import Document
from app.models.farm import FarmEvent
from app.models.jobs import BackgroundJob
from app.models.messaging import Conversation, MessageSource
from app.repositories.conversations import ConversationRepository
from app.repositories.documents import DocumentRepository
from app.schemas.documents import DocumentResponse
from app.services.auth import AuthContext
from app.services.document_storage import ALLOWED_EXTENSIONS, document_storage

MAX_SAFE_FILENAME_LENGTH = 240
_CONTENT_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".md": "text/markdown",
}
_IMAGE_CONTENT_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


class DocumentServiceError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


def _safe_filename(filename: str) -> str:
    filename = filename.replace("\\", "/").split("/")[-1]
    filename = "".join(char for char in filename if char.isprintable() and char not in '<>:"|?*')
    filename = filename.strip().strip(".")[:MAX_SAFE_FILENAME_LENGTH]
    if not filename:
        raise DocumentServiceError(422, "The uploaded file needs a valid filename")
    return filename


def _validate_bytes(filename: str, content: bytes) -> tuple[str, str]:
    extension = PurePosixPath(filename).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise DocumentServiceError(415, "Upload a PDF, DOCX, TXT, or Markdown document")
    if extension == ".pdf" and not content.startswith(b"%PDF-"):
        raise DocumentServiceError(415, "This file does not appear to be a valid PDF")
    if extension == ".docx":
        try:
            with zipfile.ZipFile(BytesIO(content)) as archive:
                names = set(archive.namelist())
                total_size = sum(item.file_size for item in archive.infolist())
                if "word/document.xml" not in names or total_size > 50_000_000:
                    raise DocumentServiceError(415, "This Word file is invalid or expands beyond the limit")
        except zipfile.BadZipFile as error:
            raise DocumentServiceError(415, "This file does not appear to be a valid Word document") from error
    if extension in {".txt", ".md"}:
        try:
            content.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise DocumentServiceError(415, "Text documents must use UTF-8 encoding") from error
    return extension, _CONTENT_TYPES[extension]


def _validate_image_bytes(filename: str, content: bytes, content_type: str | None) -> tuple[str, str]:
    extension = PurePosixPath(filename).suffix.lower()
    normalized_type = _IMAGE_CONTENT_TYPES.get(extension)
    if not normalized_type or content_type not in {None, "", "application/octet-stream", normalized_type}:
        raise DocumentServiceError(415, "Upload a JPEG, PNG, or WebP leaf photo")
    valid_signature = (
        (extension in {".jpg", ".jpeg"} and content.startswith(b"\xff\xd8\xff"))
        or (extension == ".png" and content.startswith(b"\x89PNG\r\n\x1a\n"))
        or (extension == ".webp" and content[:4] == b"RIFF" and content[8:12] == b"WEBP")
    )
    if not valid_signature:
        raise DocumentServiceError(415, "The uploaded image format does not match its file type")
    return extension, normalized_type


async def _ensure_conversation_access(
    session: AsyncSession,
    context: AuthContext,
    conversation_id: uuid.UUID | None,
) -> None:
    if conversation_id is None:
        return
    conversation = await ConversationRepository(session).get_for_user(
        tenant_id=context.tenant_id,
        user_id=context.user_id,
        conversation_id=conversation_id,
    )
    if not conversation:
        raise DocumentServiceError(404, "Conversation not found")


async def upload_document(
    session: AsyncSession,
    context: AuthContext,
    *,
    filename: str,
    content: bytes,
    scope: str = "library",
    conversation_id: uuid.UUID | None = None,
) -> DocumentResponse:
    if not content:
        raise DocumentServiceError(422, "The uploaded file is empty")
    if len(content) > settings.max_document_upload_bytes:
        raise DocumentServiceError(413, "This file is too large; the limit is 15 MB")
    if scope not in {"library", "conversation"}:
        raise DocumentServiceError(422, "Document scope must be library or conversation")
    if scope == "library" and conversation_id is not None:
        raise DocumentServiceError(422, "Library documents do not belong to one conversation")
    if scope == "conversation" and conversation_id is None:
        raise DocumentServiceError(422, "A conversation document needs a conversation ID")
    await _ensure_conversation_access(session, context, conversation_id)

    safe_name = _safe_filename(filename)
    extension, content_type = _validate_bytes(safe_name, content)
    checksum = hashlib.sha256(content).hexdigest()
    duplicate = await DocumentRepository(session).get_duplicate(
        tenant_id=context.tenant_id,
        sha256=checksum,
        scope=scope,
    )
    if duplicate:
        raise DocumentServiceError(409, "This document is already in your library")

    document_id = uuid.uuid4()
    storage_key = document_storage.new_key(context.tenant_id, document_id, extension)
    document = Document(
        id=document_id,
        tenant_id=context.tenant_id,
        uploaded_by_user_id=context.user_id,
        conversation_id=conversation_id,
        scope=scope,
        filename=safe_name,
        storage_key=storage_key,
        content_type=content_type,
        size_bytes=len(content),
        sha256=checksum,
        processing_status="uploaded",
    )
    session.add(document)
    try:
        await session.flush()
        session.add(
            BackgroundJob(
                tenant_id=context.tenant_id,
                document_id=document.id,
                job_type="document_ingest",
                status="pending",
                payload={},
            )
        )
        await document_storage.save(document.storage_key, content)
        await session.commit()
        await session.refresh(document)
    except IntegrityError as error:
        await session.rollback()
        raise DocumentServiceError(409, "This document already exists") from error
    except Exception:
        await session.rollback()
        await document_storage.delete(storage_key)
        raise
    return DocumentResponse.model_validate(document)


async def upload_leaf_image(
    session: AsyncSession,
    context: AuthContext,
    *,
    conversation_id: uuid.UUID,
    filename: str,
    content_type: str | None,
    content: bytes,
) -> DocumentResponse:
    if not content:
        raise DocumentServiceError(422, "The image is empty")
    if len(content) > settings.max_leaf_image_bytes:
        raise DocumentServiceError(413, "Leaf images must be 10 MB or smaller")
    await _ensure_conversation_access(session, context, conversation_id)
    safe_name = _safe_filename(filename)
    extension, normalized_type = _validate_image_bytes(safe_name, content, content_type)
    checksum = hashlib.sha256(content).hexdigest()
    document_id = uuid.uuid4()
    storage_key = document_storage.new_key(context.tenant_id, document_id, extension)
    image = Document(
        id=document_id,
        tenant_id=context.tenant_id,
        uploaded_by_user_id=context.user_id,
        conversation_id=conversation_id,
        scope="conversation",
        asset_type="image",
        filename=safe_name,
        storage_key=storage_key,
        content_type=normalized_type,
        size_bytes=len(content),
        sha256=checksum,
        processing_status="ready",
    )
    session.add(image)
    try:
        await session.flush()
        await document_storage.save(storage_key, content)
        await session.commit()
        await session.refresh(image)
    except Exception:
        await session.rollback()
        await document_storage.delete(storage_key)
        raise
    return DocumentResponse.model_validate(image)


async def list_library_documents(
    session: AsyncSession, context: AuthContext
) -> list[DocumentResponse]:
    documents = await DocumentRepository(session).list_library(context.tenant_id)
    return [DocumentResponse.model_validate(document) for document in documents]


async def get_document(
    session: AsyncSession, context: AuthContext, document_id: uuid.UUID
) -> Document:
    document = await DocumentRepository(session).get_for_tenant(context.tenant_id, document_id)
    if not document:
        raise DocumentServiceError(404, "Document not found")
    if document.scope == "conversation":
        await _ensure_conversation_access(session, context, document.conversation_id)
    return document


async def retry_document(
    session: AsyncSession, context: AuthContext, document_id: uuid.UUID
) -> DocumentResponse:
    document = await get_document(session, context, document_id)
    if document.processing_status in {"uploaded", "processing", "ready"}:
        raise DocumentServiceError(409, "This document is not in a retryable state")
    document.processing_status = "uploaded"
    document.processing_error = None
    session.add(
        BackgroundJob(
            tenant_id=context.tenant_id,
            document_id=document.id,
            job_type="document_ingest",
            status="pending",
            payload={},
        )
    )
    await session.commit()
    await session.refresh(document)
    return DocumentResponse.model_validate(document)


async def read_document_file(
    session: AsyncSession, context: AuthContext, document_id: uuid.UUID
) -> tuple[Document, bytes]:
    document = await get_document(session, context, document_id)
    try:
        content = await document_storage.read(document.storage_key)
    except FileNotFoundError as error:
        raise DocumentServiceError(404, "The document file is no longer available") from error
    return document, content


async def read_leaf_image(
    session: AsyncSession,
    context: AuthContext,
    document_id: uuid.UUID,
) -> tuple[Document, bytes]:
    document = await get_document(session, context, document_id)
    if document.asset_type != "image" or document.scope != "conversation":
        raise DocumentServiceError(404, "Leaf image not found")
    try:
        content = await document_storage.read(document.storage_key)
    except FileNotFoundError as error:
        raise DocumentServiceError(404, "The leaf image file is no longer available") from error
    return document, content


async def delete_document(
    session: AsyncSession, context: AuthContext, document_id: uuid.UUID
) -> None:
    document = await get_document(session, context, document_id)
    storage_key = document.storage_key
    await session.execute(
        delete(MessageSource).where(
            MessageSource.tenant_id == context.tenant_id,
            MessageSource.document_id == document_id,
        )
    )
    await session.execute(
        update(FarmEvent)
        .where(
            FarmEvent.tenant_id == context.tenant_id,
            FarmEvent.source_document_id == document_id,
        )
        .values(source_document_id=None)
    )
    await session.delete(document)
    await session.commit()
    await document_storage.delete(storage_key)
