import json
import uuid

import pytest
from agents.tool_context import ToolContext

from app.agent import memory_tools
from app.agent.memory_tools import FarmerAgentContext, web_extract, web_search
from app.integrations import web_search as web_search_integration
from app.integrations.web_search import (
    ExtractedPage,
    SearchCandidate,
    TavilyExtractProvider,
    TavilySearchProvider,
)
from app.services.memory_store import MemoryFileStore


@pytest.mark.asyncio
async def test_search_normalizes_candidates_and_extract_reorders_provider_results(monkeypatch) -> None:
    provider = TavilySearchProvider()
    extract_provider = TavilyExtractProvider()

    async def fake_post(endpoint, payload):
        if endpoint.endswith("/search"):
            assert payload["include_raw_content"] is False
            return {
                "results": [
                    {"title": "Farm guide", "url": "https://example.com/guide", "content": "short snippet", "published_date": "2026-05-01"}
                ]
            }
        return {
            "results": [
                {"url": "https://example.org/second", "raw_content": "Second page"},
                {"url": "https://example.com/first", "raw_content": "First page"},
            ],
            "failed_results": [],
        }

    async def public_https(url):
        return web_search_integration.normalize_url(url)

    monkeypatch.setattr(provider, "_post", fake_post)
    monkeypatch.setattr(extract_provider, "_post", fake_post)
    monkeypatch.setattr(web_search_integration, "validate_public_https_url", public_https)
    candidates = await provider.search(query="farm fertilizer advice", language="en")
    assert candidates[0].title == "Farm guide"
    assert candidates[0].position == 1

    pages = await extract_provider.extract(
        urls=["https://example.com/first", "https://example.org/second"],
        query="fertilizer",
    )
    assert [page.requested_url for page in pages] == [
        "https://example.com/first",
        "https://example.org/second",
    ]
    assert [page.content for page in pages] == ["First page", "Second page"]


@pytest.mark.asyncio
async def test_extractor_rejects_non_https_private_and_credentialed_urls() -> None:
    for url in (
        "http://example.com/page",
        "https://127.0.0.1/admin",
        "https://10.0.0.2/private",
        "https://user:password@example.com/secret",
        "https://example.com:8443/page",
        "https://service.local/page",
    ):
        with pytest.raises(ValueError):
            await web_search_integration.validate_public_https_url(url)


@pytest.mark.asyncio
async def test_model_web_tools_emit_research_progress_and_bounded_context(monkeypatch, tmp_path) -> None:
    candidate = SearchCandidate(
        title="Official crop guide",
        url="https://example.com/crop-guide",
        description="A trusted farming guide snippet",
        position=1,
    )
    events = []

    async def fake_search(**_kwargs):
        return [candidate]

    async def fake_extract(*, urls, query):
        assert urls == [candidate.url]
        assert query == "wheat fertilizer guidance"
        return [
            ExtractedPage(
                requested_url=candidate.url,
                content="# Crop guide\nApply according to the local label.",
                error=None,
                published_date="2026-02-01",
            )
        ]

    async def collect(event):
        events.append(event)

    async def pass_public_url(url):
        return web_search_integration.normalize_url(url)

    monkeypatch.setattr(web_search_integration.tavily_search_provider, "search", fake_search)
    monkeypatch.setattr(web_search_integration.tavily_extract_provider, "extract", fake_extract)
    monkeypatch.setattr(memory_tools, "validate_public_https_url", pass_public_url)
    context = FarmerAgentContext(
        tenant_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        conversation_id=uuid.uuid4(),
        memory_store=MemoryFileStore(tmp_path),
        preferred_language="en",
        progress_sink=collect,
    )

    search_tool_context = ToolContext(
        context=context,
        tool_name="web_search",
        tool_call_id="call-search",
        tool_arguments="{}",
    )
    search_result = await web_search.on_invoke_tool(
        search_tool_context,
        json.dumps({"query": "wheat fertilizer guidance", "max_results": 3}),
    )
    assert json.loads(search_result)["data"]["web"][0]["url"] == candidate.url

    extract_tool_context = ToolContext(
        context=context,
        tool_name="web_extract",
        tool_call_id="call-extract",
        tool_arguments="{}",
    )
    extract_result = await web_extract.on_invoke_tool(
        extract_tool_context,
        json.dumps({"urls": [candidate.url]}),
    )
    parsed = json.loads(extract_result)
    assert parsed["results"][0]["citation_id"] == "S1"
    assert parsed["results"][0]["content"].startswith("# Crop guide")
    assert context.sources[0].url == candidate.url
    assert [event["type"] for event in events] == [
        "search_started",
        "search_results",
        "source_reading",
        "source_context",
    ]

    rejected = await web_extract.on_invoke_tool(
        extract_tool_context,
        json.dumps({"urls": ["https://not-in-search-results.example/anything"]}),
    )
    assert json.loads(rejected)["failed_results"]
