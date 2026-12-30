import asyncio
import ipaddress
import socket
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlsplit, urlunsplit

import httpx

from app.core.config import settings

TAVILY_SEARCH_URL = "https://api.tavily.com/search"
TAVILY_EXTRACT_URL = "https://api.tavily.com/extract"
MAX_SEARCH_RESULTS = 8
MAX_EXTRACT_URLS = 5


class WebProviderError(Exception):
    pass


@dataclass(frozen=True)
class SearchCandidate:
    title: str
    url: str
    description: str
    position: int
    published_date: str | None = None


@dataclass(frozen=True)
class ExtractedPage:
    requested_url: str
    content: str | None
    error: str | None
    published_date: str | None = None


class SearchProvider(Protocol):
    async def search(
        self,
        *,
        query: str,
        language: str,
        max_results: int = 6,
        max_age_hours: int | None = None,
    ) -> list[SearchCandidate]: ...


class ExtractProvider(Protocol):
    async def extract(self, *, urls: list[str], query: str) -> list[ExtractedPage]: ...


def normalize_url(url: str) -> str:
    parsed = urlsplit(url.strip())
    if not parsed.scheme or not parsed.netloc:
        raise ValueError("URL must be absolute")
    if parsed.scheme.lower() not in {"http", "https"}:
        raise ValueError("Only web URLs are accepted")
    if parsed.username or parsed.password:
        raise ValueError("URLs containing credentials are not allowed")
    hostname = (parsed.hostname or "").rstrip(".").lower()
    if not hostname:
        raise ValueError("URL host is missing")
    try:
        host_address = ipaddress.ip_address(hostname)
    except ValueError:
        host_address = None
    netloc = f"[{hostname}]" if host_address and host_address.version == 6 else hostname
    if parsed.port:
        netloc = f"{netloc}:{parsed.port}"
    return urlunsplit((parsed.scheme.lower(), netloc, parsed.path or "/", parsed.query, ""))


async def validate_public_https_url(url: str) -> str:
    normalized = normalize_url(url)
    parsed = urlsplit(normalized)
    hostname = parsed.hostname or ""
    if parsed.scheme != "https":
        raise ValueError("Only HTTPS pages can be extracted")
    if parsed.username or parsed.password:
        raise ValueError("URLs containing credentials are not allowed")
    if parsed.port not in (None, 443):
        raise ValueError("Only the standard HTTPS port is allowed")
    if (
        hostname in {"localhost", "localhost.localdomain"}
        or hostname.endswith((".local", ".internal", ".localhost", ".lan"))
        or "." not in hostname
    ):
        raise ValueError("Private or local hostnames are not allowed")

    try:
        literal_address = ipaddress.ip_address(hostname)
    except ValueError:
        literal_address = None
    if literal_address is not None:
        if not literal_address.is_global:
            raise ValueError("Private or reserved IP addresses are not allowed")
        return normalized

    try:
        records = await asyncio.to_thread(
            socket.getaddrinfo,
            hostname,
            443,
            type=socket.SOCK_STREAM,
        )
    except OSError as error:
        raise ValueError("The URL hostname could not be resolved") from error

    addresses = {record[4][0] for record in records}
    if not addresses:
        raise ValueError("The URL hostname has no public address")
    for address in addresses:
        try:
            resolved = ipaddress.ip_address(address.split("%", 1)[0])
        except ValueError as error:
            raise ValueError("The URL hostname resolved to an invalid address") from error
        if not resolved.is_global:
            raise ValueError("The URL hostname resolves to a private or reserved address")
    return normalized


class TavilyAPIClient:
    def _api_key(self) -> str:
        key = settings.tavily_api_key.get_secret_value().strip() if settings.tavily_api_key else ""
        if not key:
            raise WebProviderError("Web search is not configured yet. Set TAVILY_API_KEY in .env.")
        return key

    async def _post(self, endpoint: str, payload: dict[str, object]) -> dict[str, object]:
        key = self._api_key()
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(settings.web_search_timeout_seconds, connect=8.0),
                follow_redirects=False,
            ) as client:
                response = await client.post(
                    endpoint,
                    headers={"Authorization": f"Bearer {key}"},
                    json=payload,
                )
                response.raise_for_status()
                data = response.json()
        except httpx.TimeoutException as error:
            raise WebProviderError("The web provider timed out. Try a narrower search.") from error
        except httpx.HTTPStatusError as error:
            if error.response.status_code == 429:
                raise WebProviderError("The web provider is rate-limiting requests. Try again shortly.") from error
            raise WebProviderError(f"The web provider returned HTTP {error.response.status_code}.") from error
        except (httpx.HTTPError, ValueError) as error:
            raise WebProviderError("The web provider could not complete the request.") from error
        if not isinstance(data, dict):
            raise WebProviderError("The web provider returned an invalid response.")
        return data

class TavilySearchProvider(TavilyAPIClient):
    async def search(
        self,
        *,
        query: str,
        language: str,
        max_results: int = 6,
        max_age_hours: int | None = None,
    ) -> list[SearchCandidate]:
        body: dict[str, object] = {
            "query": query[:400],
            "search_depth": "basic",
            "max_results": max(1, min(max_results, MAX_SEARCH_RESULTS)),
            "include_answer": False,
            "include_raw_content": False,
            "include_published_date": True,
            "safe_search": True,
        }
        if language:
            body["language"] = language
        if settings.tavily_search_country:
            body["country"] = settings.tavily_search_country.strip().lower()
        if max_age_hours is not None:
            body["max_age_hours"] = max(0, min(max_age_hours, 720))

        data = await self._post(TAVILY_SEARCH_URL, body)
        raw_results = data.get("results")
        if not isinstance(raw_results, list):
            raise WebProviderError("The web provider returned no result list.")

        candidates: list[SearchCandidate] = []
        for result in raw_results[:MAX_SEARCH_RESULTS]:
            if not isinstance(result, dict):
                continue
            url = result.get("url")
            if not isinstance(url, str):
                continue
            try:
                normalized_url = normalize_url(url)
            except ValueError:
                continue
            title = str(result.get("title") or normalized_url)[:400]
            description = str(result.get("content") or result.get("description") or "")[:500]
            published = result.get("published_date")
            candidates.append(
                SearchCandidate(
                    title=title,
                    url=normalized_url,
                    description=description,
                    position=len(candidates) + 1,
                    published_date=str(published) if published else None,
                )
            )
        return candidates

class TavilyExtractProvider(TavilyAPIClient):
    async def extract(
        self,
        *,
        urls: list[str],
        query: str,
    ) -> list[ExtractedPage]:
        if not urls or len(urls) > MAX_EXTRACT_URLS:
            raise ValueError(f"Select between 1 and {MAX_EXTRACT_URLS} URLs to extract")

        normalized_urls: list[str] = []
        for url in urls:
            normalized_urls.append(await validate_public_https_url(url))

        data = await self._post(
            TAVILY_EXTRACT_URL,
            {
                "urls": normalized_urls,
                "query": query[:400] if query else None,
                "extract_depth": "basic",
                "format": "markdown",
                "include_published_date": True,
                "include_usage": False,
            },
        )

        result_map: dict[str, dict[str, object]] = {}
        for result in data.get("results", []) if isinstance(data.get("results", []), list) else []:
            if isinstance(result, dict) and isinstance(result.get("url"), str):
                try:
                    result_map[normalize_url(result["url"])] = result
                except ValueError:
                    continue
        failed_map: dict[str, str] = {}
        for result in data.get("failed_results", []) if isinstance(data.get("failed_results", []), list) else []:
            if isinstance(result, dict) and isinstance(result.get("url"), str):
                try:
                    failed_map[normalize_url(result["url"])] = str(result.get("error") or "Extraction failed")
                except ValueError:
                    continue

        # Tavily doesn't guarantee response ordering; always return in request order.
        pages: list[ExtractedPage] = []
        for requested_url in normalized_urls:
            result = result_map.get(requested_url)
            if result:
                raw_content = result.get("raw_content")
                pages.append(
                    ExtractedPage(
                        requested_url=requested_url,
                        content=str(raw_content) if raw_content else None,
                        error=None if raw_content else "No readable page text was returned",
                        published_date=str(result.get("published_date"))
                        if result.get("published_date")
                        else None,
                    )
                )
            else:
                pages.append(
                    ExtractedPage(
                        requested_url=requested_url,
                        content=None,
                        error=failed_map.get(requested_url, "The provider did not return this URL"),
                    )
                )
        return pages


tavily_search_provider: SearchProvider = TavilySearchProvider()
tavily_extract_provider: ExtractProvider = TavilyExtractProvider()
