import asyncio
import json
import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Awaitable, Callable, Literal

from agents import RunContextWrapper, function_tool

from app.integrations.vision_client import VisionServiceClient, VisionServiceError, vision_service_client
from app.integrations.web_search import (
    MAX_EXTRACT_URLS,
    MAX_SEARCH_RESULTS,
    SearchCandidate,
    WebProviderError,
    normalize_url,
    tavily_extract_provider,
    tavily_search_provider,
    validate_public_https_url,
)
from app.services.memory_store import MemoryEditRequest, MemoryFileStore
from app.services.document_retrieval import retrieve_document_evidence
from app.services.document_storage import document_storage
from app.services.past_conversations import search_past_conversations
from app.schemas.vision import VisionPrediction

MAX_SEARCH_CALLS = 3
MAX_EXTRACTED_PAGES = 5
MAX_PAGE_CHARACTERS = 6_000
MAX_TOTAL_EXTRACTED_CHARACTERS = 18_000
_BASE64_IMAGE_PATTERN = re.compile(r"data:image/[a-zA-Z0-9.+-]+;base64,[a-zA-Z0-9+/=\s]+")


@dataclass(frozen=True)
class WebCitation:
    citation_id: str
    title: str
    url: str | None
    excerpt: str
    retrieved_at: str
    published_date: str | None
    provider: str = "tavily"
    source_type: str = "web"
    document_id: uuid.UUID | None = None
    page_number: int | None = None


@dataclass(frozen=True)
class AttachedLeafImage:
    document_id: uuid.UUID
    filename: str
    content_type: str
    storage_key: str


@dataclass(frozen=True)
class CompletedLeafDiagnosis:
    image: AttachedLeafImage
    prediction: VisionPrediction | None
    error_message: str | None = None


ProgressSink = Callable[[dict[str, Any]], Awaitable[None]]


@dataclass
class FarmerAgentContext:
    tenant_id: uuid.UUID
    user_id: uuid.UUID
    conversation_id: uuid.UUID
    memory_store: MemoryFileStore
    preferred_language: str = "en"
    progress_sink: ProgressSink | None = None
    search_candidates: dict[str, SearchCandidate] = field(default_factory=dict)
    last_search_query: str = ""
    search_count: int = 0
    extract_attempted_urls: set[str] = field(default_factory=set)
    failed_extract_urls: dict[str, str] = field(default_factory=dict)
    extracted_character_count: int = 0
    extracted_content_by_url: dict[str, str] = field(default_factory=dict)
    sources: list[WebCitation] = field(default_factory=list)
    citation_ids_by_key: dict[str, str] = field(default_factory=dict)
    image_attachments: list[AttachedLeafImage] = field(default_factory=list)
    vision_client: VisionServiceClient = field(default_factory=lambda: vision_service_client)
    vision_diagnoses: list[CompletedLeafDiagnosis] = field(default_factory=list)


async def _emit(ctx: FarmerAgentContext, event: dict[str, Any]) -> None:
    if ctx.progress_sink:
        await ctx.progress_sink(event)


@function_tool
async def manage_memory(
    ctx: RunContextWrapper[FarmerAgentContext],
    target: Literal["user", "memory"],
    operations_json: str,
) -> str:
    """Add, patch, or remove concise memory entries in USER.md or MEMORY.md.

    target is 'user' for USER.md preferences or 'memory' for workspace MEMORY.md.
    operations_json must be a JSON array. Add/remove items use
    {"action":"add|remove","content":"exact entry text"}; patch uses
    {"action":"patch","old_text":"exact existing entry","new_text":"replacement"}.
    The memory service checks duplicates, safety, exact patch targets, and size limits.
    """
    try:
        request = MemoryEditRequest.model_validate_json(
            json.dumps({"target": target, "operations": json.loads(operations_json)})
        )
    except (ValueError, TypeError) as error:
        return json.dumps({"ok": False, "reason": f"Invalid operation format: {error}"})

    result = await ctx.context.memory_store.edit(
        ctx.context.tenant_id,
        ctx.context.user_id,
        request,
    )
    return json.dumps(result, ensure_ascii=False)


@function_tool
async def search_conversation_history(
    ctx: RunContextWrapper[FarmerAgentContext],
    query: str,
) -> str:
    """Search this farmer's earlier saved conversations when past details matter."""
    results = await search_past_conversations(
        tenant_id=ctx.context.tenant_id,
        user_id=ctx.context.user_id,
        current_conversation_id=ctx.context.conversation_id,
        query=query,
    )
    return json.dumps(results, ensure_ascii=False)


@function_tool
async def search_my_documents(
    ctx: RunContextWrapper[FarmerAgentContext],
    query: str,
    max_results: int = 5,
) -> str:
    """Search this farmer's uploaded library and current-chat documents; never searches other tenants."""
    context = ctx.context
    query = " ".join(query.split())[:2_000]
    await _emit(context, {"type": "document_search_started", "query": query})
    try:
        evidence = await retrieve_document_evidence(
            tenant_id=context.tenant_id,
            conversation_id=context.conversation_id,
            query=query,
            limit=max(1, min(max_results, 5)),
        )
    except Exception:
        await _emit(
            context,
            {"type": "tool_error", "tool": "search_my_documents", "message": "Document search is unavailable right now."},
        )
        return json.dumps({"success": False, "error": "Document search is unavailable right now."})

    results = []
    for item in evidence:
        source_key = f"document:{item.document_id}:{item.page_number or 0}"
        citation_id = context.citation_ids_by_key.get(source_key)
        if citation_id is None:
            citation_id = f"D{sum(1 for source in context.sources if source.source_type == 'document') + 1}"
            context.citation_ids_by_key[source_key] = citation_id
            source = WebCitation(
                citation_id=citation_id,
                title=item.filename,
                url=None,
                excerpt=" ".join(item.content.split())[:500],
                retrieved_at=datetime.now(UTC).isoformat(),
                published_date=None,
                provider="document_rag",
                source_type="document",
                document_id=item.document_id,
                page_number=item.page_number,
            )
            context.sources.append(source)
            await _emit(
                context,
                {
                    "type": "source_context",
                    "source": {
                        "citation_id": source.citation_id,
                        "title": source.title,
                        "url": source.url,
                        "excerpt": source.excerpt,
                        "retrieved_at": source.retrieved_at,
                        "published_date": source.published_date,
                        "provider": source.provider,
                        "source_type": source.source_type,
                        "document_id": str(source.document_id),
                        "page_number": source.page_number,
                    },
                },
            )
        results.append(
            {
                "citation_id": citation_id,
                "document": item.filename,
                "page_number": item.page_number,
                "relevant_text": item.content,
            }
        )
    return json.dumps(
        {"success": True, "results": results, "message": None if results else "No relevant passages were found."},
        ensure_ascii=False,
    )


@function_tool
async def web_search(
    ctx: RunContextWrapper[FarmerAgentContext],
    query: str,
    max_results: int = 6,
    max_age_hours: int | None = None,
) -> str:
    """Find current public webpages. Returns candidates and snippets only, not full pages."""
    context = ctx.context
    if context.search_count >= MAX_SEARCH_CALLS:
        return json.dumps({"success": False, "error": "Search limit reached for this reply."})

    query = " ".join(query.split())[:400]
    if len(query) < 3:
        return json.dumps({"success": False, "error": "Search query is too short."})

    context.search_count += 1
    context.last_search_query = query
    await _emit(context, {"type": "search_started", "query": query})
    try:
        provider_candidates = await tavily_search_provider.search(
            query=query,
            language=context.preferred_language,
            max_results=max(1, min(max_results, MAX_SEARCH_RESULTS)),
            max_age_hours=max_age_hours,
        )
    except WebProviderError as error:
        await _emit(context, {"type": "tool_error", "tool": "web_search", "message": str(error)})
        return json.dumps({"success": False, "error": str(error)})

    async def validate_candidate(candidate: SearchCandidate) -> SearchCandidate | None:
        try:
            safe_url = await validate_public_https_url(candidate.url)
        except ValueError:
            return None
        return SearchCandidate(
            title=candidate.title,
            url=safe_url,
            description=candidate.description,
            position=candidate.position,
            published_date=candidate.published_date,
        )

    checked_candidates = await asyncio.gather(
        *(validate_candidate(candidate) for candidate in provider_candidates)
    )
    candidates = [
        SearchCandidate(
            title=candidate.title,
            url=candidate.url,
            description=candidate.description,
            position=position,
            published_date=candidate.published_date,
        )
        for position, candidate in enumerate(
            (candidate for candidate in checked_candidates if candidate), start=1
        )
    ]
    for candidate in candidates:
        context.search_candidates[candidate.url] = candidate
    normalized_results = [
        {
            "title": item.title,
            "url": item.url,
            "description": item.description,
            "position": item.position,
            "published_date": item.published_date,
        }
        for item in candidates
    ]
    await _emit(
        context,
        {"type": "search_results", "query": query, "results": normalized_results},
    )
    return json.dumps({"success": True, "data": {"web": normalized_results}}, ensure_ascii=False)


@function_tool
async def web_extract(
    ctx: RunContextWrapper[FarmerAgentContext],
    urls: list[str],
) -> str:
    """Read up to five public pages selected from recent web_search results."""
    context = ctx.context
    requested_urls = list(dict.fromkeys(urls))
    if not requested_urls or len(requested_urls) > MAX_EXTRACT_URLS:
        return json.dumps({"success": False, "error": f"Select between 1 and {MAX_EXTRACT_URLS} URLs."})

    accepted: list[str] = []
    failed_results: list[dict[str, str]] = []
    for raw_url in requested_urls:
        try:
            normalized_url = normalize_url(raw_url)
        except ValueError as error:
            failed_results.append({"url": raw_url[:500], "error": str(error)})
            continue
        if normalized_url not in context.search_candidates:
            failed_results.append(
                {"url": normalized_url, "error": "Extract only URLs returned by web_search in this session."}
            )
            continue
        if normalized_url in context.extracted_content_by_url:
            continue
        if normalized_url in context.failed_extract_urls:
            failed_results.append(
                {"url": normalized_url, "error": context.failed_extract_urls[normalized_url]}
            )
            continue
        if normalized_url not in context.extract_attempted_urls:
            accepted.append(normalized_url)

    if len(context.extract_attempted_urls) + len(accepted) > MAX_EXTRACTED_PAGES:
        return json.dumps({"success": False, "error": "Page extraction limit reached for this reply."})
    context.extract_attempted_urls.update(accepted)

    for url in accepted:
        candidate = context.search_candidates[url]
        await _emit(
            context,
            {
                "type": "source_reading",
                "url": url,
                "title": candidate.title,
            },
        )

    pages = []
    if accepted:
        try:
            pages = await tavily_extract_provider.extract(urls=accepted, query=context.last_search_query)
        except (WebProviderError, ValueError) as error:
            for url in accepted:
                context.failed_extract_urls[url] = "Page extraction failed"
            await _emit(context, {"type": "tool_error", "tool": "web_extract", "message": str(error)})
            return json.dumps(
                {
                    "success": False,
                    "results": [],
                    "failed_results": failed_results
                    + [{"url": url, "error": "Page extraction failed"} for url in accepted],
                },
                ensure_ascii=False,
            )

    extracted: list[dict[str, Any]] = []
    page_map = {page.requested_url: page for page in pages}
    for url in requested_urls:
        try:
            normalized_url = normalize_url(url)
        except ValueError:
            continue
        if normalized_url not in context.search_candidates:
            continue
        if normalized_url in context.failed_extract_urls:
            continue
        if normalized_url in context.extracted_content_by_url:
            cached_content = context.extracted_content_by_url[normalized_url]
            existing = next((source for source in context.sources if source.url == normalized_url), None)
            if existing:
                extracted.append(
                    {"citation_id": existing.citation_id, "url": normalized_url, "content": cached_content}
                )
            continue
        page = page_map.get(normalized_url)
        candidate = context.search_candidates.get(normalized_url)
        if not page or page.error or not page.content or not candidate:
            message = page.error if page and page.error else "Extraction failed"
            context.failed_extract_urls[normalized_url] = message
            failed_results.append({"url": normalized_url, "error": message})
            await _emit(
                context,
                {"type": "source_failed", "url": normalized_url, "message": message},
            )
            continue

        content = _BASE64_IMAGE_PATTERN.sub("[embedded image omitted]", page.content)
        remaining = MAX_TOTAL_EXTRACTED_CHARACTERS - context.extracted_character_count
        if remaining <= 0:
            failed_results.append({"url": normalized_url, "error": "Total page context budget reached"})
            continue
        bounded_content = content[: min(MAX_PAGE_CHARACTERS, remaining)]
        citation_id = f"S{sum(1 for source in context.sources if source.source_type == 'web') + 1}"
        excerpt = " ".join(bounded_content.split())[:500]
        retrieved_at = datetime.now(UTC).isoformat()
        source = WebCitation(
            citation_id=citation_id,
            title=candidate.title,
            url=normalized_url,
            excerpt=excerpt,
            retrieved_at=retrieved_at,
            published_date=page.published_date or candidate.published_date,
        )
        context.sources.append(source)
        context.extracted_content_by_url[normalized_url] = bounded_content
        context.extracted_character_count += len(bounded_content)
        await _emit(
            context,
            {
                "type": "source_context",
                "source": {
                    "citation_id": source.citation_id,
                    "title": source.title,
                    "url": source.url,
                    "excerpt": source.excerpt,
                    "retrieved_at": source.retrieved_at,
                    "published_date": source.published_date,
                    "provider": source.provider,
                },
            },
        )
        extracted.append(
            {
                "citation_id": citation_id,
                "title": candidate.title,
                "url": normalized_url,
                "content": bounded_content,
                "truncated": len(content) > len(bounded_content),
                "published_date": source.published_date,
            }
        )

    return json.dumps(
        {"success": bool(extracted), "results": extracted, "failed_results": failed_results},
        ensure_ascii=False,
    )


@function_tool
async def diagnose_leaf(
    ctx: RunContextWrapper[FarmerAgentContext],
    attachment_number: int = 1,
) -> str:
    """Analyze one leaf photo attached to the current farmer message; attachment_number is 1-based."""
    context = ctx.context
    if attachment_number < 1 or attachment_number > len(context.image_attachments):
        return json.dumps({"status": "failed", "message": "That attached image is not available."})

    image = context.image_attachments[attachment_number - 1]
    await _emit(
        context,
        {"type": "vision_started", "attachment_id": str(image.document_id), "filename": image.filename},
    )
    try:
        image_bytes = await document_storage.read(image.storage_key)
        prediction = await context.vision_client.predict(
            filename=image.filename,
            content_type=image.content_type,
            image_bytes=image_bytes,
        )
    except (OSError, ValueError, VisionServiceError) as error:
        message = str(error) if isinstance(error, VisionServiceError) else "The uploaded image is no longer available."
        context.vision_diagnoses.append(
            CompletedLeafDiagnosis(image=image, prediction=None, error_message=message)
        )
        await _emit(
            context,
            {"type": "vision_error", "attachment_id": str(image.document_id), "message": message},
        )
        return json.dumps({"status": "failed", "message": message}, ensure_ascii=False)

    context.vision_diagnoses.append(CompletedLeafDiagnosis(image=image, prediction=prediction))
    result = prediction.model_dump(mode="json")
    result["attachment_id"] = str(image.document_id)
    result["filename"] = image.filename
    await _emit(context, {"type": "vision_result", "diagnosis": result})
    return json.dumps(result, ensure_ascii=False)
