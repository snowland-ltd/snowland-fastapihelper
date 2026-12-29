# -*- coding: utf-8 -*-
"""Core abstractions for the SEO (search engine optimization) module.

The module focuses on *search engine indexing submission*: notifying search
engines about newly published or updated URLs so they can be crawled and
indexed quickly. Each search engine exposes a different endpoint, payload
format and authentication scheme, so the shared behaviour is captured by
``SeoProvider``, while HTTP I/O is delegated to ``snowland_http.HttpClient``.
"""
import asyncio
import urllib.parse
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Sequence

from snowland_http import HttpClient, HttpResponse, RateLimitConfig


class SeoAction(Enum):
    """Kind of indexing notification (maps to Google's ``type`` field)."""

    URL_UPDATED = "URL_UPDATED"
    URL_DELETED = "URL_DELETED"


class SeoError(Exception):
    """Base exception raised for SEO operations."""


class SeoConfigError(SeoError, ValueError):
    """Raised when a provider's configuration is missing or invalid."""


class UnsupportedOperation(SeoError):
    """Raised when a provider does not support the requested operation."""


@dataclass
class SeoResult:
    """Outcome of a single SEO operation against one search engine."""

    provider: str
    success: bool
    submitted: int = 0
    failed: int = 0
    message: str = ""
    raw: Any = None

    @property
    def ok(self) -> bool:
        """Alias of ``success`` for convenient checks."""
        return self.success


@dataclass
class SeoBatchResult:
    """Aggregated outcomes of an operation across multiple search engines."""

    results: List[SeoResult] = field(default_factory=list)

    @property
    def success(self) -> bool:
        """True only when every included provider succeeded."""
        if not self.results:
            return True
        return all(result.success for result in self.results)

    @property
    def submitted(self) -> int:
        """Total number of URLs accepted across all providers."""
        return sum(result.submitted for result in self.results)

    @property
    def failed(self) -> int:
        """Total number of URLs rejected across all providers."""
        return sum(result.failed for result in self.results)

    def by_provider(self, name: str) -> Optional[SeoResult]:
        """Return the result for ``name``, or None when it was not included."""
        key = name.strip().lower()
        for result in self.results:
            if result.provider == key:
                return result
        return None


class SeoProvider(ABC):
    """Search-engine adapter abstraction.

    Concrete providers implement URL submission. Sitemap ping has a default
    that raises ``UnsupportedOperation`` so engines without ping support need
    no boilerplate.
    """

    name: str = ""

    @abstractmethod
    async def submit_urls(
        self,
        urls: Sequence[str],
        *,
        action: SeoAction = SeoAction.URL_UPDATED,
    ) -> SeoResult:
        """Submit ``urls`` to this search engine."""

    async def ping_sitemap(self, sitemap_url: str) -> SeoResult:
        """Notify this search engine about a sitemap URL."""
        raise UnsupportedOperation(
            f"provider {self.name!r} does not support sitemap ping"
        )

    def result(
        self,
        *,
        success: bool,
        submitted: int = 0,
        failed: int = 0,
        message: str = "",
        raw: Any = None,
    ) -> SeoResult:
        """Build a ``SeoResult`` tagged with this provider's name."""
        return SeoResult(
            provider=self.name,
            success=success,
            submitted=submitted,
            failed=failed,
            message=message,
            raw=raw,
        )

    async def close(self) -> None:
        """Release any resources held by this provider (no-op by default)."""


class HttpSeoProvider(SeoProvider):
    """Base class for SEO providers built on ``snowland_http.HttpClient``.

    Handles transport selection (sync backends run in a worker thread so the
    public API stays async), URL validation and consistent conversion of
    transport failures into ``SeoResult`` objects.
    """

    def __init__(
        self,
        client: Optional[HttpClient] = None,
        *,
        backend: str = "auto",
        rate_limit: Optional[RateLimitConfig] = None,
    ) -> None:
        """
        Args:
            client: a configured ``HttpClient`` to reuse; when omitted one is
                created from ``backend`` and ``rate_limit``.
            backend: snowland-http backend name (``auto`` / ``stdlib`` /
                ``requests`` / ``httpx`` / ``aiohttp``).
            rate_limit: optional ``RateLimitConfig`` applied to outgoing calls.
        """
        self._client = (
            client
            if client is not None
            else HttpClient(backend=backend, rate_limit=rate_limit)
        )

    @property
    def client(self) -> HttpClient:
        """Underlying ``snowland_http.HttpClient``."""
        return self._client

    @staticmethod
    def normalize_urls(urls: Sequence[str]) -> List[str]:
        """Validate and deduplicate ``urls``, preserving their order.

        Raises:
            SeoError: when ``urls`` is empty or contains an invalid URL.
        """
        cleaned: List[str] = []
        seen = set()
        for raw in urls:
            url = raw.strip() if isinstance(raw, str) else ""
            parsed = urllib.parse.urlparse(url)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                raise SeoError(f"invalid URL for SEO submission: {raw!r}")
            if url not in seen:
                seen.add(url)
                cleaned.append(url)
        if not cleaned:
            raise SeoError("no URLs to submit")
        return cleaned

    async def safe_request(
        self,
        method: str,
        url: str,
        **kwargs: Any,
    ) -> HttpResponse:
        """Send a request via ``HttpClient``, wrapping failures as ``SeoError``.

        Keyword arguments (``headers``, ``params``, ``data``, ``json``,
        ``timeout``, ...) are forwarded to ``snowland_http``. Async-capable
        backends are awaited directly; synchronous backends run in a worker
        thread so callers always use the same async interface.
        """
        scheme = getattr(self._client.backend, "scheme", "sync")
        try:
            if scheme in ("async", "both"):
                return await self._client.request_async(method, url, **kwargs)
            return await asyncio.to_thread(
                self._client.request, method, url, **kwargs
            )
        except Exception as exc:
            raise SeoError(
                f"SEO request to {self.name!r} failed: {exc}"
            ) from exc

    async def close(self) -> None:
        """Close the underlying HTTP client."""
        scheme = getattr(self._client.backend, "scheme", "sync")
        if scheme in ("async", "both"):
            await self._client.close_async()
        else:
            await asyncio.to_thread(self._client.close)
