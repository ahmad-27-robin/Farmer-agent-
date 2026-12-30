import asyncio
import io
import re
import zipfile
from dataclasses import dataclass

from docx import Document as WordDocument
from openai import AsyncOpenAI
from pypdf import PdfReader

from app.core.config import settings
from app.models.documents import EMBEDDING_DIMENSIONS
from app.services.document_storage import document_storage

MAX_EXTRACTED_DOCUMENT_CHARACTERS = 2_000_000
MAX_DOCUMENT_PAGES = 500
MAX_DOCUMENT_CHUNKS = 3_000
CHUNK_CHARACTERS = 1_800
CHUNK_OVERLAP_CHARACTERS = 240


class DocumentProcessingError(Exception):
    pass


@dataclass(frozen=True)
class TextChunk:
    index: int
    content: str
    page_number: int | None


def _normalize_text(text: str) -> str:
    text = text.replace("\x00", " ").replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[\t\f\v ]+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def _split_page(text: str, page_number: int | None, start_index: int) -> list[TextChunk]:
    normalized = _normalize_text(text)
    chunks: list[TextChunk] = []
    start = 0
    while start < len(normalized):
        end = min(start + CHUNK_CHARACTERS, len(normalized))
        if end < len(normalized):
            boundary = max(normalized.rfind(" ", start + CHUNK_CHARACTERS // 2, end), normalized.rfind("\n", start + CHUNK_CHARACTERS // 2, end))
            if boundary > start:
                end = boundary
        part = normalized[start:end].strip()
        if len(part) >= 40:
            chunks.append(TextChunk(start_index + len(chunks), part, page_number))
        if end >= len(normalized):
            break
        start = max(start + 1, end - CHUNK_OVERLAP_CHARACTERS)
    return chunks


def split_document_pages(pages: list[tuple[int | None, str]]) -> list[TextChunk]:
    chunks: list[TextChunk] = []
    for page_number, text in pages:
        chunks.extend(_split_page(text, page_number, len(chunks)))
        if len(chunks) > MAX_DOCUMENT_CHUNKS:
            raise DocumentProcessingError("This document has too much text to index safely")
    if not chunks:
        raise DocumentProcessingError(
            "No selectable text was found. This may be a scanned PDF; OCR support is not enabled yet."
        )
    if sum(len(chunk.content) for chunk in chunks) > MAX_EXTRACTED_DOCUMENT_CHARACTERS:
        raise DocumentProcessingError("The extracted text exceeds the document processing limit")
    return chunks


def extract_document_pages(content: bytes, filename: str) -> list[tuple[int | None, str]]:
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if extension == "pdf":
        try:
            reader = PdfReader(io.BytesIO(content), strict=False)
            if len(reader.pages) > MAX_DOCUMENT_PAGES:
                raise DocumentProcessingError(f"PDFs are limited to {MAX_DOCUMENT_PAGES} pages")
            return [(index + 1, page.extract_text() or "") for index, page in enumerate(reader.pages)]
        except DocumentProcessingError:
            raise
        except Exception as error:
            raise DocumentProcessingError("The PDF could not be read") from error

    if extension == "docx":
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                entries = archive.infolist()
                if len(entries) > 2_000 or sum(entry.file_size for entry in entries) > 50_000_000:
                    raise DocumentProcessingError("The Word document expands beyond the safety limit")
            document = WordDocument(io.BytesIO(content))
            parts = [paragraph.text for paragraph in document.paragraphs]
            for table in document.tables:
                for row in table.rows:
                    parts.append(" | ".join(cell.text for cell in row.cells))
            return [(None, "\n".join(parts))]
        except DocumentProcessingError:
            raise
        except Exception as error:
            raise DocumentProcessingError("The Word document could not be read") from error

    if extension in {"txt", "md"}:
        try:
            return [(None, content.decode("utf-8-sig"))]
        except UnicodeDecodeError as error:
            raise DocumentProcessingError("Text documents must use UTF-8 encoding") from error

    raise DocumentProcessingError("Unsupported document type")


async def embed_chunks(chunks: list[TextChunk]) -> list[list[float]]:
    key = settings.openai_api_key.get_secret_value().strip() if settings.openai_api_key else ""
    if not key:
        raise DocumentProcessingError("OPENAI_API_KEY is required to index document text")

    embeddings: list[list[float]] = []
    async with AsyncOpenAI(api_key=key, timeout=60.0) as client:
        for start in range(0, len(chunks), 64):
            batch = chunks[start : start + 64]
            response = await client.embeddings.create(
                model=settings.embedding_model,
                input=[chunk.content for chunk in batch],
            )
            ordered = sorted(response.data, key=lambda item: item.index)
            vectors = [item.embedding for item in ordered]
            if any(len(vector) != EMBEDDING_DIMENSIONS for vector in vectors):
                raise DocumentProcessingError(
                    f"Embedding dimensions must be {EMBEDDING_DIMENSIONS}; configure a compatible model"
                )
            embeddings.extend(vectors)
    if len(embeddings) != len(chunks):
        raise DocumentProcessingError("The embedding provider returned an incomplete batch")
    return embeddings


async def embed_query(query: str) -> list[float]:
    key = settings.openai_api_key.get_secret_value().strip() if settings.openai_api_key else ""
    if not key:
        raise DocumentProcessingError("OPENAI_API_KEY is required to search document embeddings")
    async with AsyncOpenAI(api_key=key, timeout=45.0) as client:
        response = await client.embeddings.create(model=settings.embedding_model, input=query[:2_000])
    vector = response.data[0].embedding
    if len(vector) != EMBEDDING_DIMENSIONS:
        raise DocumentProcessingError(
            f"Embedding dimensions must be {EMBEDDING_DIMENSIONS}; configure a compatible model"
        )
    return vector


async def extract_and_embed(storage_key: str, filename: str) -> tuple[list[TextChunk], list[list[float]]]:
    content = await document_storage.read(storage_key)
    pages = await asyncio.to_thread(extract_document_pages, content, filename)
    chunks = await asyncio.to_thread(split_document_pages, pages)
    vectors = await embed_chunks(chunks)
    return chunks, vectors
