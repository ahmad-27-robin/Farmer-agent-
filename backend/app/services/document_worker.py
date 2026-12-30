import asyncio
import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select

from app.core.config import settings
from app.db.session import AsyncSessionFactory
from app.models.documents import Document, DocumentChunk
from app.models.jobs import BackgroundJob
from app.services.document_processing import DocumentProcessingError, extract_and_embed

logger = logging.getLogger(__name__)
DOCUMENT_JOB_TYPE = "document_ingest"
MAX_JOB_ATTEMPTS = 3
STALE_JOB_MINUTES = 30


async def recover_interrupted_document_jobs() -> None:
    now = datetime.now(UTC)
    stale_before = now - timedelta(minutes=STALE_JOB_MINUTES)
    async with AsyncSessionFactory() as session:
        stale_jobs = await session.scalars(
            select(BackgroundJob).where(
                BackgroundJob.job_type == DOCUMENT_JOB_TYPE,
                BackgroundJob.status == "running",
                BackgroundJob.started_at < stale_before,
            )
        )
        for job in stale_jobs:
            job.status = "pending"
            job.available_at = now
            job.error_message = "Recovered after an interrupted document-processing run"
            if job.document_id:
                document = await session.get(Document, job.document_id)
                if document and document.processing_status == "processing":
                    document.processing_status = "uploaded"
        await session.commit()


async def _claim_next_job() -> tuple[uuid.UUID, uuid.UUID, uuid.UUID, int] | None:
    async with AsyncSessionFactory() as session:
        async with session.begin():
            result = await session.execute(
                select(BackgroundJob)
                .where(
                    BackgroundJob.job_type == DOCUMENT_JOB_TYPE,
                    BackgroundJob.status == "pending",
                    BackgroundJob.available_at <= datetime.now(UTC),
                    BackgroundJob.attempt_count < MAX_JOB_ATTEMPTS,
                )
                .order_by(BackgroundJob.available_at, BackgroundJob.created_at)
                .with_for_update(skip_locked=True)
                .limit(1)
            )
            job = result.scalar_one_or_none()
            if not job:
                return None
            if not job.document_id:
                job.status = "failed"
                job.finished_at = datetime.now(UTC)
                job.error_message = "Document ingestion job has no document"
                return None
            document = await session.scalar(
                select(Document).where(
                    Document.id == job.document_id,
                    Document.tenant_id == job.tenant_id,
                )
            )
            if not document:
                job.status = "failed"
                job.finished_at = datetime.now(UTC)
                job.error_message = "Document no longer exists"
                return None
            job.status = "running"
            job.started_at = datetime.now(UTC)
            job.attempt_count += 1
            job.error_message = None
            document.processing_status = "processing"
            document.processing_error = None
            return job.id, job.tenant_id, job.document_id, job.attempt_count


async def process_document_job(
    job_id: uuid.UUID,
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    attempt_count: int,
) -> None:
    async with AsyncSessionFactory() as session:
        document = await session.scalar(
            select(Document).where(Document.id == document_id, Document.tenant_id == tenant_id)
        )
        if not document:
            return
        storage_key, filename = document.storage_key, document.filename

    try:
        chunks, vectors = await extract_and_embed(storage_key, filename)
        async with AsyncSessionFactory() as session:
            async with session.begin():
                document = await session.scalar(
                    select(Document).where(
                        Document.id == document_id,
                        Document.tenant_id == tenant_id,
                    )
                )
                job = await session.get(BackgroundJob, job_id)
                if not document or not job:
                    return
                await session.execute(
                    delete(DocumentChunk).where(
                        DocumentChunk.tenant_id == tenant_id,
                        DocumentChunk.document_id == document_id,
                    )
                )
                session.add_all(
                    [
                        DocumentChunk(
                            tenant_id=tenant_id,
                            document_id=document_id,
                            chunk_index=chunk.index,
                            content=chunk.content,
                            page_number=chunk.page_number,
                            embedding=vector,
                        )
                        for chunk, vector in zip(chunks, vectors, strict=True)
                    ]
                )
                document.processing_status = "ready"
                document.processing_error = None
                job.status = "completed"
                job.finished_at = datetime.now(UTC)
                job.error_message = None
    except DocumentProcessingError as error:
        await _mark_failure(job_id, tenant_id, document_id, str(error), retry=False)
    except Exception:
        logger.exception("Document ingestion failed", extra={"document_id": str(document_id)})
        retry = attempt_count < MAX_JOB_ATTEMPTS
        public_message = (
            "Document processing hit a temporary error and will retry."
            if retry
            else "Document processing failed after retries. You can retry it from My Documents."
        )
        await _mark_failure(
            job_id,
            tenant_id,
            document_id,
            public_message,
            retry=retry,
            attempt_count=attempt_count,
        )


async def _mark_failure(
    job_id: uuid.UUID,
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    message: str,
    *,
    retry: bool,
    attempt_count: int = 0,
) -> None:
    now = datetime.now(UTC)
    async with AsyncSessionFactory() as session:
        async with session.begin():
            job = await session.get(BackgroundJob, job_id)
            document = await session.scalar(
                select(Document).where(
                    Document.id == document_id,
                    Document.tenant_id == tenant_id,
                )
            )
            if not job:
                return
            job.error_message = message
            if retry:
                job.status = "pending"
                job.available_at = now + timedelta(seconds=10 * max(attempt_count, 1))
                if document:
                    document.processing_status = "uploaded"
                    document.processing_error = message
            else:
                job.status = "failed"
                job.finished_at = now
                if document:
                    document.processing_status = "failed"
                    document.processing_error = message


async def run_document_worker(stop_event: asyncio.Event) -> None:
    try:
        await recover_interrupted_document_jobs()
    except Exception:
        logger.exception("Could not recover document jobs")

    while not stop_event.is_set():
        try:
            job = await _claim_next_job()
            if job:
                await process_document_job(*job)
                continue
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Document worker loop failed")
        try:
            await asyncio.wait_for(
                stop_event.wait(), timeout=settings.document_worker_poll_seconds
            )
        except TimeoutError:
            pass
